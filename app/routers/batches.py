from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_admin
from app.models.admin import (
    AdminUser,
    BatchAttentionItem,
    BatchBroadcast,
    BatchFieldUpdate,
    SaarthiGuide,
    TransportVendor,
    TripBatch,
    TripLeader,
)
from app.models.legacy import Notification, User
from app.schemas.trips import (
    AssignCrewRequest,
    BroadcastRequest,
    FieldUpdateRequest,
    UpdateTransportRequest,
)
from app.services.exports import generate_pnl_pdf_bytes
from app.services.manifest_aggregator import get_batch_manifest

router = APIRouter(prefix="/batches", tags=["Batches"])


def _get_batch_or_404(db: Session, batch_id: int) -> TripBatch:
    batch = (
        db.query(TripBatch)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
            joinedload(TripBatch.transport_vendor),
            joinedload(TripBatch.hotel),
        )
        .filter(TripBatch.id == batch_id)
        .first()
    )
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    return batch


@router.get("/{batch_id}/manifest")
def get_manifest(
    batch_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    passengers = get_batch_manifest(db, batch)
    cleared = sum(1 for p in passengers if p["biometricStatus"] == "cleared")
    return {
        "batchId": batch.id,
        "batchCode": batch.batch_code,
        "tripTitle": batch.trip.title if batch.trip else "",
        "startDate": batch.start_date.isoformat(),
        "totalCount": len(passengers),
        "clearedCount": cleared,
        "passengers": passengers,
    }


def _record_broadcast(
    db: Session,
    batch: TripBatch,
    channel: str,
    title: str,
    message: str,
    admin_id: int,
):
    passengers = get_batch_manifest(db, batch)
    recipient_count = len(passengers) or batch.booked_seats

    # Also create in-app Notification for matching registered users in legacy `users` table
    emails = [p.get("email") for p in passengers if p.get("email")]
    if emails:
        try:
            matched_users = db.query(User).filter(User.email_address.in_(emails)).all()
            for u in matched_users:
                db.add(Notification(user_id=u.id, title=title, message=message))
        except Exception:
            pass

    record = BatchBroadcast(
        batch_id=batch.id,
        channel=channel,
        title=title,
        message=message,
        recipient_count=recipient_count,
        sent_by_id=admin_id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "broadcastId": record.id,
        "batchId": batch.id,
        "channel": record.channel,
        "recipientCount": record.recipient_count,
        "sentAt": record.sent_at,
        "message": "Broadcast queued and delivered to batch pilgrims",
    }


@router.post("/{batch_id}/broadcast")
def broadcast_departure_alert(
    batch_id: int,
    payload: BroadcastRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    title = payload.title or f"Update for {batch.trip.title if batch.trip else batch.batch_code}"
    return _record_broadcast(db, batch, payload.channel, title, payload.message, current_admin.id)


@router.post("/{batch_id}/broadcast-sms")
def broadcast_ongoing_sms(
    batch_id: int,
    payload: BroadcastRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    title = payload.title or f"Live Trip Alert ({batch.batch_code})"
    return _record_broadcast(db, batch, "sms", title, payload.message, current_admin.id)


@router.post("/{batch_id}/field-updates", status_code=status.HTTP_201_CREATED)
def add_field_update(
    batch_id: int,
    payload: FieldUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    author = payload.authorName or (batch.leader.full_name if batch.leader else current_admin.full_name)

    update = BatchFieldUpdate(
        batch_id=batch.id,
        author_name=author,
        author_role="Trip Leader" if batch.leader else "Operations Desk",
        update_type=payload.updateType,
        message=payload.message,
    )
    db.add(update)

    if payload.currentLocation is not None:
        batch.current_location = payload.currentLocation
    if payload.nextDestination is not None:
        batch.next_destination = payload.nextDestination
    if payload.nextEta is not None:
        batch.next_eta = payload.nextEta
    if payload.weatherCondition is not None:
        batch.weather_condition = payload.weatherCondition
    if payload.paxAccounted is not None:
        batch.pax_accounted = payload.paxAccounted
    if payload.vitalsSummary is not None:
        batch.vitals_summary = payload.vitalsSummary
    batch.last_gps_ping_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(update)

    return {
        "id": update.id,
        "batchId": batch.id,
        "authorName": update.author_name,
        "authorRole": update.author_role,
        "updateType": update.update_type,
        "message": update.message,
        "createdAt": update.created_at,
    }


@router.get("/{batch_id}/pnl-report")
def download_pnl_report(
    batch_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    trip = batch.trip
    gross = batch.gross_revenue_inr or (batch.booked_seats * (trip.base_price if trip else 0))
    cost = batch.vendor_cost_inr
    net = batch.net_revenue_inr or max(0, gross - cost)
    pdf_bytes = generate_pnl_pdf_bytes({
        "title": trip.title if trip else batch.batch_code,
        "batchCode": batch.batch_code,
        "circuit": trip.circuit_region if trip else "",
        "seasonLabel": batch.season_label or "Standard Season",
        "completedRangeLabel": f"{batch.start_date.strftime('%d %b')} - {batch.end_date.strftime('%d %b %Y')}",
        "paxServed": batch.booked_seats,
        "grossRevenueInr": gross,
        "vendorCostInr": cost,
        "netRevenueInr": net,
        "settlementStatus": batch.settlement_status,
        "leaderName": batch.leader.full_name if batch.leader else "Unassigned",
        "leaderRating": batch.leader_rating,
        "saarthiName": batch.saarthi.full_name if batch.saarthi else "Unassigned",
        "saarthiRating": batch.saarthi_rating,
        "rating": batch.avg_rating,
        "reviewCount": batch.review_count,
        "highlightedReview": batch.highlighted_review,
    })
    clean_code = batch.batch_code.replace("#", "")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pnl-audit-{clean_code}.pdf"'},
    )


@router.patch("/{batch_id}/assign-crew")
def assign_batch_crew(
    batch_id: int,
    payload: AssignCrewRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    if payload.leaderId is not None:
        leader = db.query(TripLeader).filter(TripLeader.id == payload.leaderId).first()
        if not leader:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip Leader not found")
        batch.leader_id = leader.id
        batch.leader_confirmed = True

    if payload.saarthiId is not None:
        saarthi = db.query(SaarthiGuide).filter(SaarthiGuide.id == payload.saarthiId).first()
        if not saarthi:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saarthi Guide not found")
        batch.saarthi_id = saarthi.id
        batch.saarthi_confirmed = True

    if batch.leader_id:
        for item in (
            db.query(BatchAttentionItem)
            .filter(
                BatchAttentionItem.batch_id == batch.id,
                BatchAttentionItem.action_type == "assign_leader",
                BatchAttentionItem.is_resolved.is_(False),
            )
            .all()
        ):
            item.is_resolved = True
            item.resolved_at = datetime.now(timezone.utc)
            item.resolved_by_id = current_admin.id

    db.commit()
    return {"batchId": batch.id, "leaderId": batch.leader_id, "saarthiId": batch.saarthi_id}


@router.patch("/{batch_id}/transport")
def update_batch_transport(
    batch_id: int,
    payload: UpdateTransportRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    if payload.transportVendorId is not None:
        vendor = db.query(TransportVendor).filter(TransportVendor.id == payload.transportVendorId).first()
        if not vendor:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transport vendor not found")
        batch.transport_vendor_id = vendor.id
        batch.vehicle_label = payload.vehicleLabel or f"{vendor.vehicle_type} #{vendor.vehicle_number or 'TBD'}"
        batch.driver_name = payload.driverName or vendor.driver_name
        batch.driver_phone = payload.driverPhone or vendor.driver_phone
    else:
        if payload.vehicleLabel is not None:
            batch.vehicle_label = payload.vehicleLabel
        if payload.driverName is not None:
            batch.driver_name = payload.driverName
        if payload.driverPhone is not None:
            batch.driver_phone = payload.driverPhone

    batch.transport_verified = payload.transportVerified
    if payload.transportVerified:
        for item in (
            db.query(BatchAttentionItem)
            .filter(
                BatchAttentionItem.batch_id == batch.id,
                BatchAttentionItem.action_type == "update_transport",
                BatchAttentionItem.is_resolved.is_(False),
            )
            .all()
        ):
            item.is_resolved = True
            item.resolved_at = datetime.now(timezone.utc)
            item.resolved_by_id = current_admin.id

    db.commit()
    return {
        "batchId": batch.id,
        "vehicleLabel": batch.vehicle_label,
        "driverName": batch.driver_name,
        "transportVerified": batch.transport_verified,
    }


@router.patch("/{batch_id}/verify-manifest")
def verify_batch_manifest(
    batch_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = _get_batch_or_404(db, batch_id)
    batch.manifest_verified = True
    batch.biometrics_cleared_count = max(batch.biometrics_cleared_count, batch.booked_seats)
    batch.activity_status = "success"
    batch.activity_label = "Biometrics 100% Cleared"
    batch.activity_updated_at = datetime.now(timezone.utc)

    for item in (
        db.query(BatchAttentionItem)
        .filter(
            BatchAttentionItem.batch_id == batch.id,
            BatchAttentionItem.action_type == "verify_manifest",
            BatchAttentionItem.is_resolved.is_(False),
        )
        .all()
    ):
        item.is_resolved = True
        item.resolved_at = datetime.now(timezone.utc)
        item.resolved_by_id = current_admin.id

    db.commit()
    return {"batchId": batch.id, "manifestVerified": True}
