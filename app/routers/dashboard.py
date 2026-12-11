import math
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_admin
from app.models.admin import (
    AdminUser,
    BatchAttentionItem,
    SaarthiGuide,
    TripBatch,
    TripLeader,
    TripPackage,
)
from app.models.legacy import Saarthi_Form
from app.schemas.trips import BatchResolveRequest
from app.services.exports import rows_to_csv_bytes
from app.services.manifest_aggregator import get_batch_manifest

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _format_departure_countdown(start_date: date) -> str:
    delta = (start_date - date.today()).days
    if delta == 0:
        return "Departs Today"
    if delta == 1:
        return "Departs Tomorrow"
    if delta > 1:
        return f"Departure in {delta} days · {start_date.strftime('%d %b %Y')}"
    return f"Departed {-delta}d ago · {start_date.strftime('%d %b %Y')}"


@router.get("/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    today = date.today()
    next_30 = today + timedelta(days=30)
    next_7 = today + timedelta(days=7)

    total_trips = db.query(func.count(TripPackage.id)).scalar() or 0
    published = db.query(func.count(TripPackage.id)).filter(TripPackage.status == "published").scalar() or 0
    drafts = db.query(func.count(TripPackage.id)).filter(TripPackage.status == "draft").scalar() or 0

    upcoming_batches_30d = (
        db.query(TripBatch)
        .filter(
            TripBatch.lifecycle_status.in_(["upcoming", "scheduled"]),
            TripBatch.start_date >= today,
            TripBatch.start_date <= next_30,
        )
        .all()
    )
    upcoming_count = len(upcoming_batches_30d)
    ongoing_count = (
        db.query(func.count(TripBatch.id))
        .filter(TripBatch.lifecycle_status == "ongoing")
        .scalar()
        or 0
    )
    completed_count = (
        db.query(func.count(TripBatch.id))
        .filter(TripBatch.lifecycle_status == "completed")
        .scalar()
        or 0
    )
    action_needed = (
        db.query(func.count(BatchAttentionItem.id))
        .filter(BatchAttentionItem.is_resolved.is_(False))
        .scalar()
        or 0
    )
    critical_count = (
        db.query(func.count(BatchAttentionItem.id))
        .filter(BatchAttentionItem.is_resolved.is_(False), BatchAttentionItem.severity == "critical")
        .scalar()
        or 0
    )

    upcoming_travellers = sum(b.booked_seats for b in upcoming_batches_30d)
    total_seats = sum(b.total_seats for b in upcoming_batches_30d)
    avg_occupancy = round((upcoming_travellers / total_seats) * 100, 1) if total_seats > 0 else 0.0
    sold_out_departures = sum(
        1 for b in upcoming_batches_30d if b.booking_status == "sold_out" or b.booked_seats >= b.total_seats
    )
    departures_this_week = sum(1 for b in upcoming_batches_30d if today <= b.start_date <= next_7)
    batches_without_leader = sum(1 for b in upcoming_batches_30d if b.leader_id is None)

    health_status = "Healthy"
    if critical_count > 0 or batches_without_leader > 0:
        health_status = "Attention"
    if critical_count >= 3:
        health_status = "Critical"

    active_leaders = db.query(func.count(TripLeader.id)).filter(TripLeader.status == "active").scalar() or 0
    on_leave_leaders = db.query(func.count(TripLeader.id)).filter(TripLeader.status == "on_leave").scalar() or 0
    verified_saarthis = (
        db.query(func.count(SaarthiGuide.id))
        .filter(SaarthiGuide.status == "active", SaarthiGuide.is_verified.is_(True))
        .scalar()
        or 0
    )
    try:
        saarthi_form_count = db.query(func.count(Saarthi_Form.id)).scalar() or 0
    except Exception:
        saarthi_form_count = 0

    return {
        "kpis": {
            "totalTrips": total_trips,
            "published": published,
            "upcoming": upcoming_count,
            "ongoing": ongoing_count,
            "completed": completed_count,
            "drafts": drafts,
            "actionNeeded": action_needed,
        },
        "operationalOverview": {
            "healthStatus": health_status,
            "upcomingTravellers": upcoming_travellers,
            "averageOccupancy": avg_occupancy,
            "soldOutDepartures": sold_out_departures,
            "departuresThisWeek": departures_this_week,
            "batchesWithoutLeader": batches_without_leader,
        },
        "quickActions": {
            "activeLeaders": active_leaders,
            "onLeaveLeaders": on_leave_leaders,
            "verifiedSaarthis": verified_saarthis,
            "saarthiApplications": saarthi_form_count,
            "liveAlertsCount": action_needed,
        },
    }


@router.get("/attention-trips")
def get_attention_trips(
    severity: str = Query("all", pattern="^(all|critical|warning|resolved)$"),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    all_items = (
        db.query(BatchAttentionItem)
        .options(
            joinedload(BatchAttentionItem.batch).joinedload(TripBatch.trip),
            joinedload(BatchAttentionItem.batch).joinedload(TripBatch.leader),
            joinedload(BatchAttentionItem.batch).joinedload(TripBatch.saarthi),
        )
        .order_by(BatchAttentionItem.is_resolved.asc(), BatchAttentionItem.id.asc())
        .all()
    )

    counts = {
        "all": sum(1 for i in all_items if not i.is_resolved),
        "critical": sum(1 for i in all_items if not i.is_resolved and i.severity == "critical"),
        "warning": sum(1 for i in all_items if not i.is_resolved and i.severity == "warning"),
        "resolved": sum(1 for i in all_items if i.is_resolved),
    }

    if severity == "resolved":
        filtered = [i for i in all_items if i.is_resolved]
    elif severity == "critical":
        filtered = [i for i in all_items if not i.is_resolved and i.severity == "critical"]
    elif severity == "warning":
        filtered = [i for i in all_items if not i.is_resolved and i.severity == "warning"]
    else:
        filtered = [i for i in all_items if not i.is_resolved]

    items_out = []
    for item in filtered:
        b = item.batch
        trip = b.trip if b else None
        leader_name = b.leader.full_name if b and b.leader else "Unassigned"
        saarthi_name = b.saarthi.full_name if b and b.saarthi else "Unassigned"
        items_out.append({
            "id": item.id,
            "batchId": b.id if b else None,
            "tripId": trip.id if trip else None,
            "title": trip.title if trip else "Unknown Trip",
            "tripCode": trip.trip_code if trip else "",
            "batchCode": b.batch_code if b else "",
            "severity": "resolved" if item.is_resolved else item.severity,
            "departureDate": b.start_date.isoformat() if b else None,
            "departureLabel": (
                f"{_format_departure_countdown(b.start_date)} | {b.boarding_time or '06:00 AM IST'}"
                if b
                else ""
            ),
            "issueDescription": item.issue_description,
            "capacitySummary": (
                f"{b.booked_seats}/{b.total_seats} Pilgrims Allocated ({b.booking_status.replace('_', ' ').title()})"
                if b
                else ""
            ),
            "transportSummary": (b.vehicle_label or b.passes_status or "Transport pending") if b else "",
            "crewSummary": f"Leader: {leader_name} · Saarthi: {saarthi_name}",
            "actionType": item.action_type,
            "actionLabel": item.action_label,
            "isResolved": item.is_resolved,
            "resolvedAt": item.resolved_at,
        })

    return {"counts": counts, "items": items_out}


@router.post("/attention-trips/batch-resolve")
def batch_resolve_attention_items(
    payload: Optional[BatchResolveRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    q = db.query(BatchAttentionItem).filter(BatchAttentionItem.is_resolved.is_(False))
    if payload and payload.ids:
        q = q.filter(BatchAttentionItem.id.in_(payload.ids))
    else:
        # Eligible non-critical warnings resolved in bulk by default
        q = q.filter(BatchAttentionItem.severity != "critical")

    items = q.all()
    now = datetime.now(timezone.utc)
    resolved_ids = []
    for item in items:
        item.is_resolved = True
        item.resolved_at = now
        item.resolved_by_id = current_admin.id
        resolved_ids.append(item.id)

    db.commit()
    return {
        "resolvedCount": len(resolved_ids),
        "resolvedIds": resolved_ids,
        "message": f"Resolved {len(resolved_ids)} eligible operational alert(s)",
    }


@router.patch("/attention-trips/{alert_id}/resolve")
def resolve_single_attention_item(
    alert_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    item = db.query(BatchAttentionItem).filter(BatchAttentionItem.id == alert_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attention item not found")
    item.is_resolved = True
    item.resolved_at = datetime.now(timezone.utc)
    item.resolved_by_id = current_admin.id
    db.commit()
    return {"id": item.id, "isResolved": True, "resolvedAt": item.resolved_at}


@router.get("/upcoming-departures")
def get_upcoming_departures(
    circuit: Optional[str] = Query(None),
    days: int = Query(14, ge=1, le=90),
    page: int = Query(1, ge=1),
    limit: int = Query(5, ge=1, le=50),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    today = date.today()
    end_window = today + timedelta(days=days)

    q = (
        db.query(TripBatch)
        .join(TripPackage)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
        )
        .filter(
            TripBatch.lifecycle_status.in_(["upcoming", "scheduled"]),
            TripBatch.start_date >= today,
            TripBatch.start_date <= end_window,
        )
    )
    if circuit and circuit.lower() not in ("all", "all circuits"):
        q = q.filter(
            (TripPackage.circuit_region.ilike(f"%{circuit}%"))
            | (TripPackage.category.ilike(f"%{circuit}%"))
        )

    total = q.count()
    batches = q.order_by(TripBatch.start_date.asc()).offset((page - 1) * limit).limit(limit).all()

    items = []
    for b in batches:
        trip = b.trip
        pct = round((b.booked_seats / b.total_seats) * 100) if b.total_seats > 0 else 0
        items.append({
            "batchId": b.id,
            "tripId": trip.id,
            "name": trip.title,
            "tripCode": trip.trip_code,
            "batchCode": b.batch_code,
            "region": trip.circuit_region,
            "circuit": trip.category,
            "startDate": b.start_date.isoformat(),
            "endDate": b.end_date.isoformat(),
            "scheduleLabel": f"{b.start_date.strftime('%d')}-{b.end_date.strftime('%d %b %Y')}",
            "durationLabel": f"{trip.duration_days}D / {trip.duration_nights}N",
            "startingHub": b.boarding_point or trip.ex_location or "",
            "filledPax": b.booked_seats,
            "totalPax": b.total_seats,
            "occupancyPercent": pct,
            "tripLeader": b.leader.full_name if b.leader else "Unassigned",
            "saarthi": b.saarthi.full_name if b.saarthi else "Unassigned",
            "bookingStatus": b.booking_status,
        })

    return {
        "totalBatchesInWindow": total,
        "items": items,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "totalPages": max(1, math.ceil(total / limit)),
        },
    }


@router.get("/daily-briefing/export")
def export_daily_briefing(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    today = date.today()
    batches = (
        db.query(TripBatch)
        .options(joinedload(TripBatch.trip), joinedload(TripBatch.leader), joinedload(TripBatch.saarthi))
        .filter(TripBatch.lifecycle_status.in_(["upcoming", "ongoing"]))
        .order_by(TripBatch.start_date.asc())
        .all()
    )
    headers = [
        "Batch Code",
        "Trip Title",
        "Status",
        "Start Date",
        "End Date",
        "Booked / Capacity",
        "Trip Leader",
        "Saarthi Guide",
        "Vehicle",
        "Passes / Biometrics",
    ]
    rows = [
        [
            b.batch_code,
            b.trip.title if b.trip else "",
            b.lifecycle_status.upper(),
            b.start_date.isoformat(),
            b.end_date.isoformat(),
            f"{b.booked_seats}/{b.total_seats}",
            b.leader.full_name if b.leader else "UNASSIGNED",
            b.saarthi.full_name if b.saarthi else "UNASSIGNED",
            b.vehicle_label or "Pending",
            b.passes_status or "Pending",
        ]
        for b in batches
    ]
    csv_bytes = rows_to_csv_bytes(headers, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="daily-briefing-{today.isoformat()}.csv"'},
    )


@router.get("/daily-manifests/export")
def export_daily_manifests(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    today = date.today()
    batches = (
        db.query(TripBatch)
        .options(joinedload(TripBatch.trip))
        .filter(TripBatch.lifecycle_status.in_(["upcoming", "ongoing"]))
        .order_by(TripBatch.start_date.asc())
        .all()
    )
    headers = [
        "Batch Code",
        "Trip Title",
        "Departure Date",
        "Passenger Name",
        "Age",
        "Gender",
        "Phone",
        "Seat / Pickup",
        "Biometric Status",
        "Special Assistance",
    ]
    rows = []
    for b in batches:
        for p in get_batch_manifest(db, b):
            rows.append([
                b.batch_code,
                b.trip.title if b.trip else "",
                b.start_date.isoformat(),
                p["fullName"],
                p["age"],
                p["gender"],
                p["phone"],
                p["seatOrFleetAllocation"],
                p["biometricStatus"],
                p["specialAssistance"] or "",
            ])
    csv_bytes = rows_to_csv_bytes(headers, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="daily-manifests-{today.isoformat()}.csv"'},
    )
