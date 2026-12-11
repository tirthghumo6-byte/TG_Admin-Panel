import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_admin
from app.models.admin import (
    AdminUser,
    BatchAttentionItem,
    HotelPartner,
    SaarthiGuide,
    TransportVendor,
    TripBatch,
    TripFaq,
    TripItineraryDay,
    TripLeader,
    TripPackage,
)
from app.schemas.trips import TripCreateRequest, TripUpdateRequest
from app.services.exports import rows_to_csv_bytes, rows_to_xlsx_bytes
from app.services.manifest_aggregator import LEGACY_BOOKING_SOURCES, get_batch_manifest
from app.services.trip_health import (
    compute_setup_health,
    generate_avatar_code,
    generate_batch_code,
    generate_trip_code,
    serialize_trip_detail,
)

router = APIRouter(prefix="/trips", tags=["Trips"])


def _countdown_label(start_date: date, lifecycle: str) -> str:
    if lifecycle == "ongoing":
        return "In-Transit"
    if lifecycle == "completed":
        return "Completed"
    delta = (start_date - date.today()).days
    if delta == 0:
        return "Departing Today"
    if delta == 1:
        return "Departing Tomorrow"
    if delta > 1:
        return f"Departing in {delta}d"
    return f"Departed {-delta}d ago"


def _availability_label(booked: int, total: int, waitlist: int = 0) -> str:
    remaining = max(0, total - booked)
    if remaining == 0:
        return "Sold Out" + (f" · +{waitlist}W" if waitlist else "")
    if remaining <= 4:
        return f"Filling Fast ({remaining} berths left)" + (f" +{waitlist}V" if waitlist else "")
    return f"{remaining} available"


def _filter_all_trips_rows(
    db: Session,
    search: Optional[str],
    date_range: Optional[str],
    start_date: Optional[date],
    end_date: Optional[date],
    trip_status: Optional[str],
    booking_status: Optional[str],
    category: Optional[str],
    staff_id: Optional[int],
    sort_by: str,
) -> List[Dict[str, Any]]:
    today = date.today()
    trips = (
        db.query(TripPackage)
        .options(
            joinedload(TripPackage.batches).joinedload(TripBatch.leader),
            joinedload(TripPackage.batches).joinedload(TripBatch.saarthi),
            joinedload(TripPackage.batches).joinedload(TripBatch.attention_items),
        )
        .all()
    )

    rows: List[Dict[str, Any]] = []
    for trip in trips:
        # Represent each trip's primary/next relevant batch or the draft package itself
        batches = trip.batches or [None]
        for b in batches:
            effective_start = b.start_date if b else None
            effective_end = b.end_date if b else None
            effective_lifecycle = b.lifecycle_status if b else trip.status
            effective_booking = b.booking_status if b else "closed"

            # Search filter
            if search:
                needle = search.lower().strip()
                haystack = " ".join(
                    filter(
                        None,
                        [
                            trip.title,
                            trip.trip_code,
                            trip.circuit_region,
                            trip.category,
                            trip.route_path,
                            b.batch_code if b else "",
                        ],
                    )
                ).lower()
                if needle not in haystack:
                    continue

            # Date window filter
            if date_range and date_range != "all" and effective_start:
                if date_range == "next7" and not (today <= effective_start <= today + timedelta(days=7)):
                    continue
                elif date_range == "next30" and not (today <= effective_start <= today + timedelta(days=30)):
                    continue
                elif date_range == "next45" and not (today <= effective_start <= today + timedelta(days=45)):
                    continue
            if start_date and (not effective_start or effective_start < start_date):
                continue
            if end_date and (not effective_start or effective_start > end_date):
                continue

            # Trip status filter
            if trip_status and trip_status != "all":
                ts = trip_status.lower()
                if ts in ("draft", "published", "archived") and trip.status != ts:
                    continue
                if ts in ("upcoming", "ongoing", "completed", "scheduled") and effective_lifecycle != ts:
                    continue

            # Booking status filter
            if booking_status and booking_status != "all":
                if effective_booking != booking_status.lower():
                    continue

            # Category filter
            if category and category.lower() != "all":
                cat = category.lower()
                if cat not in (trip.category or "").lower() and cat not in (trip.circuit_region or "").lower():
                    continue

            # Staff filter
            if staff_id:
                if not b or (b.leader_id != staff_id and b.saarthi_id != staff_id):
                    continue

            filled = b.booked_seats if b else 0
            total = b.total_seats if b else 0
            pct = round((filled / total) * 100) if total > 0 else 0
            needs_attention = bool(
                b and any(not ai.is_resolved for ai in (b.attention_items or []))
            )

            rows.append({
                "id": trip.id,
                "batchId": b.id if b else None,
                "avatarCode": trip.avatar_code,
                "title": trip.title,
                "tripCode": trip.trip_code,
                "batchCode": b.batch_code if b else trip.trip_code,
                "category": trip.category,
                "circuitRegion": trip.circuit_region,
                "activityStatus": b.activity_status if b else ("info" if trip.status == "draft" else "success"),
                "activityLabel": (
                    b.activity_label
                    if b and b.activity_label
                    else ("Draft in Progress" if trip.status == "draft" else "Ready for Departure")
                ),
                "circuitRoute": {
                    "title": trip.route_title or trip.circuit_region,
                    "path": trip.route_path or trip.ex_location or "",
                    "meta": trip.route_meta or "",
                },
                "dates": {
                    "startDate": effective_start.isoformat() if effective_start else None,
                    "endDate": effective_end.isoformat() if effective_end else None,
                    "dateRangeLabel": (
                        f"{effective_start.strftime('%b %d')} - {effective_end.strftime('%b %d, %Y')}"
                        if effective_start and effective_end
                        else "Unscheduled"
                    ),
                    "durationLabel": f"{trip.duration_days}D / {trip.duration_nights}N",
                    "countdownLabel": (
                        _countdown_label(effective_start, effective_lifecycle)
                        if effective_start
                        else "Draft"
                    ),
                    "batchType": b.batch_type if b else "Template",
                },
                "capacity": {
                    "filled": filled,
                    "total": total,
                    "percent": pct,
                    "availabilityLabel": (
                        _availability_label(filled, total, b.waitlist_count) if b else "No active batch"
                    ),
                    "waitlistCount": b.waitlist_count if b else 0,
                    "minPax": b.min_pax if b else 0,
                },
                "tripStatus": trip.status,
                "lifecycleStatus": effective_lifecycle,
                "bookingStatus": effective_booking,
                "needsAttention": needs_attention,
                "leader": b.leader.full_name if b and b.leader else "Unassigned",
                "saarthi": b.saarthi.full_name if b and b.saarthi else "Unassigned",
                "_sortStart": effective_start or date.max,
                "_sortCreated": trip.created_at,
                "_sortOccupancy": pct,
            })

    if sort_by == "departure_desc":
        rows.sort(key=lambda r: r["_sortStart"], reverse=True)
    elif sort_by == "title_asc":
        rows.sort(key=lambda r: r["title"].lower())
    elif sort_by == "occupancy_desc":
        rows.sort(key=lambda r: r["_sortOccupancy"], reverse=True)
    elif sort_by == "created_desc":
        rows.sort(key=lambda r: r["_sortCreated"], reverse=True)
    else:  # departure_asc
        rows.sort(key=lambda r: r["_sortStart"])

    for r in rows:
        r.pop("_sortStart", None)
        r.pop("_sortCreated", None)
        r.pop("_sortOccupancy", None)
    return rows


@router.get("/options")
def get_trip_options(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    leaders = db.query(TripLeader).order_by(TripLeader.full_name.asc()).all()
    saarthis = db.query(SaarthiGuide).order_by(SaarthiGuide.full_name.asc()).all()
    vendors = db.query(TransportVendor).order_by(TransportVendor.name.asc()).all()
    hotels = db.query(HotelPartner).order_by(HotelPartner.name.asc()).all()

    return {
        "circuits": [
            "Central India Jyotirlinga",
            "Himalayan Yatra",
            "Temple Circuits",
            "Sacred River & Heritage",
            "Char Dham",
            "Central India",
        ],
        "faqCategories": [
            "Darshan & Access",
            "Dietary & Health",
            "Pilgrim Documents",
            "Cancellation & Refunds",
        ],
        "leaders": [
            {
                "id": l.id,
                "name": l.full_name,
                "phone": l.phone,
                "status": l.status,
                "specialty": l.specialty,
                "rating": l.rating,
            }
            for l in leaders
        ],
        "saarthis": [
            {
                "id": s.id,
                "name": s.full_name,
                "phone": s.phone,
                "specialty": s.specialty,
                "city": s.city,
                "isVerified": s.is_verified,
                "rating": s.rating,
            }
            for s in saarthis
        ],
        "transportVendors": [
            {
                "id": v.id,
                "name": v.name,
                "vehicleType": v.vehicle_type,
                "vehicleNumber": v.vehicle_number,
                "driverName": v.driver_name,
                "driverPhone": v.driver_phone,
                "seatCapacity": v.seat_capacity,
            }
            for v in vendors
        ],
        "hotels": [
            {
                "id": h.id,
                "name": h.name,
                "city": h.city,
                "tier": h.tier,
                "contactPhone": h.contact_phone,
            }
            for h in hotels
        ],
        "bookingSources": LEGACY_BOOKING_SOURCES,
    }


@router.get("/export")
def export_all_trips(
    search: Optional[str] = Query(None),
    dateRange: Optional[str] = Query("all"),
    startDate: Optional[date] = Query(None),
    endDate: Optional[date] = Query(None),
    tripStatus: Optional[str] = Query("all"),
    bookingStatus: Optional[str] = Query("all"),
    category: Optional[str] = Query("all"),
    staffId: Optional[int] = Query(None),
    sortBy: str = Query("departure_asc"),
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    rows = _filter_all_trips_rows(
        db, search, dateRange, startDate, endDate, tripStatus, bookingStatus, category, staffId, sortBy
    )
    headers = [
        "Trip Code",
        "Batch Code",
        "Title",
        "Category",
        "Route",
        "Start Date",
        "End Date",
        "Duration",
        "Occupancy",
        "Trip Status",
        "Booking Status",
        "Leader",
        "Saarthi",
    ]
    data_rows = [
        [
            r["tripCode"],
            r["batchCode"],
            r["title"],
            r["category"],
            r["circuitRoute"]["path"],
            r["dates"]["startDate"] or "",
            r["dates"]["endDate"] or "",
            r["dates"]["durationLabel"],
            f"{r['capacity']['filled']}/{r['capacity']['total']}",
            r["tripStatus"],
            r["bookingStatus"],
            r["leader"],
            r["saarthi"],
        ]
        for r in rows
    ]
    if format == "xlsx":
        content = rows_to_xlsx_bytes("All Trips", headers, data_rows)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="tirthghumo-trips.xlsx"'},
        )
    content = rows_to_csv_bytes(headers, data_rows)
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tirthghumo-trips.csv"'},
    )


def _query_upcoming_batches(
    db: Session,
    search: Optional[str],
    window: str,
    circuit: Optional[str],
) -> List[TripBatch]:
    today = date.today()
    q = (
        db.query(TripBatch)
        .join(TripPackage)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
            joinedload(TripBatch.transport_vendor),
            joinedload(TripBatch.hotel),
        )
        .filter(
            TripBatch.lifecycle_status.in_(["upcoming", "scheduled"]),
            TripBatch.start_date >= today,
        )
    )
    if window == "next7":
        q = q.filter(TripBatch.start_date <= today + timedelta(days=7))
    elif window == "next15":
        q = q.filter(TripBatch.start_date <= today + timedelta(days=15))

    if circuit and circuit.lower() not in ("all", "all circuits"):
        q = q.filter(
            (TripPackage.category.ilike(f"%{circuit}%"))
            | (TripPackage.circuit_region.ilike(f"%{circuit}%"))
        )

    batches = q.order_by(TripBatch.start_date.asc()).all()
    if search:
        needle = search.lower().strip()
        batches = [
            b
            for b in batches
            if needle
            in " ".join(
                filter(
                    None,
                    [
                        b.trip.title if b.trip else "",
                        b.trip.trip_code if b.trip else "",
                        b.trip.circuit_region if b.trip else "",
                        b.batch_code,
                        b.leader.full_name if b.leader else "",
                    ],
                )
            ).lower()
        ]
    return batches


@router.get("/upcoming")
def get_upcoming_trips(
    search: Optional[str] = Query(None),
    window: str = Query("all", pattern="^(all|next7|next15)$"),
    circuit: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    today = date.today()
    batches = _query_upcoming_batches(db, search, window, circuit)

    total_booked = sum(b.booked_seats for b in batches)
    total_capacity = sum(b.total_seats for b in batches)
    total_cleared = sum(b.biometrics_cleared_count for b in batches)
    departing_this_week = sum(1 for b in batches if today <= b.start_date <= today + timedelta(days=7))

    items = []
    for b in batches:
        trip = b.trip
        days_left = (b.start_date - today).days
        pct = round((b.booked_seats / b.total_seats) * 100) if b.total_seats > 0 else 0
        items.append({
            "batchId": b.id,
            "tripId": trip.id,
            "batchCode": b.batch_code,
            "tripCode": trip.trip_code,
            "circuit": trip.circuit_region,
            "category": trip.category,
            "countdownLabel": _countdown_label(b.start_date, b.lifecycle_status),
            "isUrgent": days_left <= 4,
            "title": trip.title,
            "routePath": trip.route_path or "",
            "boardingPoint": b.boarding_point or trip.ex_location or "",
            "boardingTime": b.boarding_time or "06:00 AM IST",
            "startDate": b.start_date.isoformat(),
            "endDate": b.end_date.isoformat(),
            "durationLabel": f"{trip.duration_days}D / {trip.duration_nights}N",
            "filledPax": b.booked_seats,
            "totalPax": b.total_seats,
            "occupancyPercent": pct,
            "availabilityLabel": _availability_label(b.booked_seats, b.total_seats, b.waitlist_count),
            "tripLeader": {
                "id": b.leader.id if b.leader else None,
                "name": b.leader.full_name if b.leader else "Unassigned",
                "phone": b.leader.phone if b.leader else None,
                "confirmed": b.leader_confirmed,
            },
            "saarthi": {
                "id": b.saarthi.id if b.saarthi else None,
                "name": b.saarthi.full_name if b.saarthi else "Unassigned",
                "phone": b.saarthi.phone if b.saarthi else None,
                "confirmed": b.saarthi_confirmed,
            },
            "fleetAndHotel": {
                "vehicle": b.vehicle_label or (b.transport_vendor.vehicle_type if b.transport_vendor else "Pending"),
                "hotel": b.hotel_label or (b.hotel.name if b.hotel else "Pending"),
            },
            "biometricsAndPasses": {
                "clearedCount": b.biometrics_cleared_count,
                "totalCount": b.booked_seats,
                "passStatus": b.passes_status or "Portal sync pending",
            },
        })

    return {
        "summary": {
            "totalBatches": len(batches),
            "totalBookedBerths": total_booked,
            "totalCapacityBerths": total_capacity,
            "occupancyPercent": round((total_booked / total_capacity) * 100) if total_capacity else 0,
            "pilgrimsBooked": total_booked,
            "openBerths": max(0, total_capacity - total_booked),
            "departingThisWeek": departing_this_week,
            "biometricSyncPercent": round((total_cleared / total_booked) * 100) if total_booked else 0,
        },
        "items": items,
    }


@router.get("/upcoming/export-rosters")
def export_upcoming_rosters(
    search: Optional[str] = Query(None),
    window: str = Query("all", pattern="^(all|next7|next15)$"),
    circuit: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batches = _query_upcoming_batches(db, search, window, circuit)
    headers = [
        "Batch Code",
        "Trip Title",
        "Start Date",
        "Boarding Point",
        "Passenger Name",
        "Age",
        "Gender",
        "Phone",
        "Seat / Pickup",
        "Biometric Status",
    ]
    rows = []
    for b in batches:
        for p in get_batch_manifest(db, b):
            rows.append([
                b.batch_code,
                b.trip.title if b.trip else "",
                b.start_date.isoformat(),
                b.boarding_point or "",
                p["fullName"],
                p["age"],
                p["gender"],
                p["phone"],
                p["seatOrFleetAllocation"],
                p["biometricStatus"],
            ])
    csv_bytes = rows_to_csv_bytes(headers, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="upcoming-rosters.csv"'},
    )


def _serialize_ongoing_batch(b: TripBatch) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    ping_label = "No ping yet"
    if b.last_gps_ping_at:
        ping_dt = b.last_gps_ping_at
        if ping_dt.tzinfo is None:
            ping_dt = ping_dt.replace(tzinfo=timezone.utc)
        mins = max(0, int((now - ping_dt).total_seconds() // 60))
        ping_label = "Just now" if mins == 0 else f"Ping: {mins}m ago"

    return {
        "batchId": b.id,
        "tripId": b.trip.id if b.trip else None,
        "batchCode": b.batch_code,
        "tripCode": b.trip.trip_code if b.trip else "",
        "currentDay": b.current_day,
        "totalDays": b.trip.duration_days if b.trip else 1,
        "liveStatusLabel": b.live_status_label or f"Day {b.current_day} Active",
        "title": b.trip.title if b.trip else "",
        "currentLocation": b.current_location or "En route",
        "nextDestination": b.next_destination or "",
        "nextEta": b.next_eta or "",
        "weatherCondition": b.weather_condition or "Clear",
        "paxAccounted": b.pax_accounted or b.booked_seats,
        "paxCount": b.booked_seats,
        "tripLeader": {
            "id": b.leader.id if b.leader else None,
            "name": b.leader.full_name if b.leader else "Unassigned",
            "phone": b.leader.phone if b.leader else None,
            "lastPingAt": b.last_gps_ping_at,
            "lastPingLabel": ping_label,
        },
        "saarthi": {
            "id": b.saarthi.id if b.saarthi else None,
            "name": b.saarthi.full_name if b.saarthi else "Unassigned",
            "specialty": b.saarthi.specialty if b.saarthi else "",
            "phone": b.saarthi.phone if b.saarthi else None,
        },
        "fleetAndVitals": {
            "vehicleInfo": b.vehicle_label or "Coach Assigned",
            "driverName": b.driver_name or (b.transport_vendor.driver_name if b.transport_vendor else ""),
            "driverPhone": b.driver_phone or (b.transport_vendor.driver_phone if b.transport_vendor else ""),
            "vitalsSummary": b.vitals_summary or "All pilgrims fit · No medical incidents reported",
        },
        "fieldUpdates": [
            {
                "id": fu.id,
                "timestamp": fu.created_at,
                "timeLabel": fu.created_at.strftime("%I:%M %p") if fu.created_at else "",
                "message": fu.message,
                "authorName": fu.author_name,
                "updateType": fu.update_type,
            }
            for fu in (b.field_updates or [])
        ],
    }


@router.get("/ongoing")
def get_ongoing_trips(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batches = (
        db.query(TripBatch)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
            joinedload(TripBatch.transport_vendor),
            joinedload(TripBatch.field_updates),
        )
        .filter(TripBatch.lifecycle_status == "ongoing")
        .order_by(TripBatch.start_date.asc())
        .all()
    )

    total_pax = sum(b.booked_seats for b in batches)
    total_accounted = sum((b.pax_accounted or b.booked_seats) for b in batches)
    active_saarthis = sum(1 for b in batches if b.saarthi_id is not None)

    return {
        "summary": {
            "activeBatches": len(batches),
            "pilgrimsInTransit": total_pax,
            "accountedPercent": round((total_accounted / total_pax) * 100) if total_pax else 100,
            "routeSafetyStatus": "Normal · Clear Corridors",
            "activeCheckIns": active_saarthis,
            "totalCheckIns": len(batches),
        },
        "items": [_serialize_ongoing_batch(b) for b in batches],
    }


@router.post("/ongoing/refresh-gps")
def refresh_ongoing_gps(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    now = datetime.now(timezone.utc)
    batches = (
        db.query(TripBatch)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
            joinedload(TripBatch.transport_vendor),
            joinedload(TripBatch.field_updates),
        )
        .filter(TripBatch.lifecycle_status == "ongoing")
        .all()
    )
    for b in batches:
        b.last_gps_ping_at = now
    db.commit()

    return {
        "syncedAt": now,
        "updatedBatches": len(batches),
        "items": [_serialize_ongoing_batch(b) for b in batches],
    }


def _query_completed_batches(
    db: Session,
    search: Optional[str],
    season: Optional[str],
) -> List[TripBatch]:
    q = (
        db.query(TripBatch)
        .join(TripPackage)
        .options(
            joinedload(TripBatch.trip),
            joinedload(TripBatch.leader),
            joinedload(TripBatch.saarthi),
        )
        .filter(TripBatch.lifecycle_status == "completed")
    )
    if season and season.lower() not in ("all", "all seasons & years"):
        q = q.filter(TripBatch.season_label.ilike(f"%{season}%"))

    batches = q.order_by(TripBatch.end_date.desc()).all()
    if search:
        needle = search.lower().strip()
        batches = [
            b
            for b in batches
            if needle
            in " ".join(
                filter(
                    None,
                    [
                        b.trip.title if b.trip else "",
                        b.trip.circuit_region if b.trip else "",
                        b.trip.trip_code if b.trip else "",
                        b.batch_code,
                    ],
                )
            ).lower()
        ]
    return batches


@router.get("/completed")
def get_completed_trips(
    search: Optional[str] = Query(None),
    season: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batches = _query_completed_batches(db, search, season)
    total = len(batches)
    paged = batches[(page - 1) * limit : page * limit]

    total_pilgrims = sum(b.booked_seats for b in batches)
    ratings = [b.avg_rating for b in batches if b.avg_rating is not None]
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else 0.0
    cleared_count = sum(1 for b in batches if b.settlement_status == "cleared")
    reconciliation_pct = round((cleared_count / len(batches)) * 100) if batches else 100
    circuits_count = len({b.trip.circuit_region for b in batches if b.trip})

    items = []
    for b in paged:
        trip = b.trip
        net = b.net_revenue_inr or max(0, (b.gross_revenue_inr or 0) - (b.vendor_cost_inr or 0))
        net_lakhs = round(net / 100000, 2)
        items.append({
            "batchId": b.id,
            "tripId": trip.id if trip else None,
            "batchCode": b.batch_code,
            "tripCode": trip.trip_code if trip else "",
            "circuit": trip.circuit_region if trip else "",
            "seasonLabel": b.season_label or "Archive",
            "startDate": b.start_date.isoformat(),
            "endDate": b.end_date.isoformat(),
            "completedRangeLabel": f"Completed {b.start_date.strftime('%d %b')} - {b.end_date.strftime('%d %b %Y')}",
            "title": trip.title if trip else "",
            "rating": b.avg_rating or 0.0,
            "reviewCount": b.review_count,
            "settlementStatus": b.settlement_status,
            "netRevenueInr": net,
            "netRevenueLabel": f"INR {net_lakhs} Lakhs Net" if net >= 100000 else f"INR {net:,} Net",
            "highlightedReview": b.highlighted_review,
            "leaderScorecard": {
                "name": b.leader.full_name if b.leader else "Unassigned",
                "rating": b.leader_rating or (b.leader.rating if b.leader else None),
            },
            "saarthiScorecard": {
                "name": b.saarthi.full_name if b.saarthi else "Unassigned",
                "rating": b.saarthi_rating or (b.saarthi.rating if b.saarthi else None),
            },
            "paxServed": b.booked_seats,
        })

    return {
        "summary": {
            "totalBatchesServed": total,
            "totalCircuits": circuits_count,
            "totalPilgrimsServed": total_pilgrims,
            "repeatPilgrimRate": 62,
            "averageRating": avg_rating,
            "npsScore": 94,
            "reconciliationPercent": reconciliation_pct,
            "reconciliationLabel": "All vendor bills audited" if reconciliation_pct == 100 else "Audits in progress",
        },
        "items": items,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "totalPages": max(1, math.ceil(total / limit)),
        },
    }


@router.get("/completed/export")
def export_completed_trips(
    search: Optional[str] = Query(None),
    season: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    batches = _query_completed_batches(db, search, season)
    headers = [
        "Batch Code",
        "Trip Title",
        "Circuit",
        "Season",
        "Start Date",
        "End Date",
        "Pax Served",
        "Rating",
        "Reviews",
        "Net Revenue (INR)",
        "Settlement Status",
    ]
    rows = [
        [
            b.batch_code,
            b.trip.title if b.trip else "",
            b.trip.circuit_region if b.trip else "",
            b.season_label or "",
            b.start_date.isoformat(),
            b.end_date.isoformat(),
            b.booked_seats,
            b.avg_rating or "",
            b.review_count,
            b.net_revenue_inr,
            b.settlement_status,
        ]
        for b in batches
    ]
    csv_bytes = rows_to_csv_bytes(headers, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="completed-trips-archive.csv"'},
    )


@router.get("")
def list_all_trips(
    search: Optional[str] = Query(None),
    dateRange: Optional[str] = Query("all"),
    startDate: Optional[date] = Query(None),
    endDate: Optional[date] = Query(None),
    tripStatus: Optional[str] = Query("all"),
    bookingStatus: Optional[str] = Query("all"),
    category: Optional[str] = Query("all"),
    staffId: Optional[int] = Query(None),
    sortBy: str = Query("departure_asc"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    all_rows = _filter_all_trips_rows(
        db, search, dateRange, startDate, endDate, tripStatus, bookingStatus, category, staffId, sortBy
    )
    total_all_packages = db.query(func.count(TripPackage.id)).scalar() or 0
    in_transit = db.query(func.count(TripBatch.id)).filter(TripBatch.lifecycle_status == "ongoing").scalar() or 0

    matched_count = len(all_rows)
    upcoming_count = sum(1 for r in all_rows if r["lifecycleStatus"] in ("upcoming", "scheduled"))
    needs_attention_count = sum(1 for r in all_rows if r["needsAttention"])

    paged = all_rows[(page - 1) * limit : page * limit]
    return {
        "summary": {
            "totalTrips": total_all_packages,
            "inTransitCount": in_transit,
            "matchedCount": matched_count,
            "upcomingCount": upcoming_count,
            "needsAttentionCount": needs_attention_count,
            "lastUpdatedAt": datetime.now(timezone.utc),
        },
        "items": paged,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": matched_count,
            "totalPages": max(1, math.ceil(matched_count / limit)),
        },
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_trip_draft(
    payload: TripCreateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    trip_code = generate_trip_code(db, payload.title)
    avatar_code = generate_avatar_code(payload.title)

    trip = TripPackage(
        trip_code=trip_code,
        avatar_code=avatar_code,
        title=payload.title.strip(),
        subtitle=payload.subtitle,
        circuit_region=payload.circuitRegion,
        category=payload.category or payload.circuitRegion,
        duration_days=payload.durationDays,
        duration_nights=payload.durationNights,
        ex_location=payload.exLocation,
        primary_sacred_node=payload.primarySacredNode,
        route_title=payload.routeTitle or payload.circuitRegion,
        route_path=payload.routePath or payload.exLocation,
        route_meta=payload.routeMeta,
        base_price=payload.basePrice,
        vip_price=payload.vipPrice,
        booking_source_key=payload.bookingSourceKey,
        status="draft",
        created_by_id=current_admin.id,
    )
    db.add(trip)
    db.flush()

    pct, items = compute_setup_health(trip)
    trip.setup_health_percent = pct
    trip.setup_health_json = items

    db.commit()
    db.refresh(trip)
    return serialize_trip_detail(trip)


@router.get("/{trip_id:int}")
def get_trip_detail(
    trip_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    trip = (
        db.query(TripPackage)
        .options(
            joinedload(TripPackage.itinerary_days),
            joinedload(TripPackage.faqs),
            joinedload(TripPackage.batches),
        )
        .filter(TripPackage.id == trip_id)
        .first()
    )
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip package not found")
    return serialize_trip_detail(trip)


@router.patch("/{trip_id:int}")
def update_trip_draft(
    trip_id: int,
    payload: TripUpdateRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    trip = (
        db.query(TripPackage)
        .options(
            joinedload(TripPackage.itinerary_days),
            joinedload(TripPackage.faqs),
            joinedload(TripPackage.batches),
        )
        .filter(TripPackage.id == trip_id)
        .first()
    )
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip package not found")

    if payload.title is not None:
        trip.title = payload.title.strip()
        trip.avatar_code = generate_avatar_code(trip.title)
    if payload.subtitle is not None:
        trip.subtitle = payload.subtitle
    if payload.circuitRegion is not None:
        trip.circuit_region = payload.circuitRegion
    if payload.category is not None:
        trip.category = payload.category
    if payload.durationDays is not None:
        trip.duration_days = payload.durationDays
    if payload.durationNights is not None:
        trip.duration_nights = payload.durationNights
    if payload.exLocation is not None:
        trip.ex_location = payload.exLocation
    if payload.primarySacredNode is not None:
        trip.primary_sacred_node = payload.primarySacredNode
    if payload.routeTitle is not None:
        trip.route_title = payload.routeTitle
    if payload.routePath is not None:
        trip.route_path = payload.routePath
    if payload.routeMeta is not None:
        trip.route_meta = payload.routeMeta
    if payload.basePrice is not None:
        trip.base_price = payload.basePrice
    if payload.vipPrice is not None:
        trip.vip_price = payload.vipPrice
    if payload.inclusions is not None:
        trip.inclusions_json = payload.inclusions
    if payload.exclusions is not None:
        trip.exclusions_json = payload.exclusions
    if payload.mealPlan is not None:
        trip.meal_plan = payload.mealPlan
    if payload.coverImageUrl is not None:
        trip.cover_image_url = payload.coverImageUrl
    if payload.coverImageName is not None:
        trip.cover_image_name = payload.coverImageName
    if payload.gallery is not None:
        if len(payload.gallery) > 12:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 12 gallery assets allowed")
        trip.gallery_json = [g.model_dump() for g in payload.gallery]
    if payload.videos is not None:
        trip.video_assets_json = [v.model_dump() for v in payload.videos]
    if payload.opsDefaults is not None:
        trip.ops_defaults_json = payload.opsDefaults.model_dump()
    if payload.bookingSourceKey is not None:
        trip.booking_source_key = payload.bookingSourceKey

    if payload.itinerary is not None:
        db.query(TripItineraryDay).filter(TripItineraryDay.trip_id == trip.id).delete()
        for day_in in payload.itinerary:
            db.add(
                TripItineraryDay(
                    trip_id=trip.id,
                    day_number=day_in.day,
                    title=day_in.title,
                    slots_json=[s.model_dump() for s in day_in.slots],
                )
            )

    if payload.faqs is not None:
        db.query(TripFaq).filter(TripFaq.trip_id == trip.id).delete()
        for idx, faq_in in enumerate(payload.faqs):
            db.add(
                TripFaq(
                    trip_id=trip.id,
                    category=faq_in.category,
                    question=faq_in.question,
                    answer=faq_in.answer,
                    sort_order=faq_in.sortOrder or idx + 1,
                )
            )

    if payload.batches is not None:
        existing_by_id = {b.id: b for b in trip.batches}
        incoming_ids = {b.id for b in payload.batches if b.id}
        for bid, existing_batch in existing_by_id.items():
            if bid not in incoming_ids:
                db.delete(existing_batch)

        ops = trip.ops_defaults_json or {}
        for idx, b_in in enumerate(payload.batches, start=1):
            if b_in.id and b_in.id in existing_by_id:
                b_obj = existing_by_id[b_in.id]
            else:
                b_obj = TripBatch(
                    trip_id=trip.id,
                    batch_code=b_in.batchCode or generate_batch_code(trip.trip_code, idx),
                )
                db.add(b_obj)
            b_obj.start_date = b_in.startDate
            b_obj.end_date = b_in.endDate
            b_obj.season_label = b_in.seasonLabel
            b_obj.batch_type = b_in.batchType
            b_obj.boarding_point = b_in.boardingPoint or ops.get("boardingPoint") or trip.ex_location
            b_obj.boarding_time = b_in.boardingTime or ops.get("boardingTime") or "06:00 AM IST"
            b_obj.total_seats = b_in.totalSeats
            b_obj.min_pax = b_in.minPax
            b_obj.base_price_override = b_in.basePriceOverride
            b_obj.vip_price_override = b_in.vipPriceOverride
            b_obj.lifecycle_status = b_in.lifecycleStatus
            b_obj.booking_status = b_in.bookingStatus
            b_obj.leader_id = b_in.leaderId if b_in.leaderId is not None else ops.get("leaderId")
            b_obj.saarthi_id = b_in.saarthiId if b_in.saarthiId is not None else ops.get("saarthiId")
            b_obj.transport_vendor_id = (
                b_in.transportVendorId if b_in.transportVendorId is not None else ops.get("transportVendorId")
            )
            b_obj.hotel_id = b_in.hotelId if b_in.hotelId is not None else ops.get("hotelId")
            b_obj.legacy_trek_date = b_in.legacyTrekDate

    db.flush()
    db.refresh(trip)
    pct, items = compute_setup_health(trip)
    trip.setup_health_percent = pct
    trip.setup_health_json = items
    trip.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(trip)
    return serialize_trip_detail(trip)


@router.post("/{trip_id:int}/publish")
def publish_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    trip = (
        db.query(TripPackage)
        .options(
            joinedload(TripPackage.itinerary_days),
            joinedload(TripPackage.faqs),
            joinedload(TripPackage.batches),
        )
        .filter(TripPackage.id == trip_id)
        .first()
    )
    if not trip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip package not found")

    pct, items = compute_setup_health(trip)
    required_keys = {"basic_info", "itinerary", "media"}
    missing = [i["label"] for i in items if i["key"] in required_keys and i["status"] != "DONE"]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": "Trip setup audit incomplete before publishing",
                "missingRequirements": missing,
                "setupHealth": {"percent": pct, "items": items},
            },
        )

    trip.status = "published"
    trip.published_at = datetime.now(timezone.utc)
    trip.setup_health_percent = pct
    trip.setup_health_json = items
    db.commit()
    db.refresh(trip)
    return serialize_trip_detail(trip)


@router.post("/{trip_id:int}/duplicate", status_code=status.HTTP_201_CREATED)
def duplicate_trip(
    trip_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    source = (
        db.query(TripPackage)
        .options(joinedload(TripPackage.itinerary_days), joinedload(TripPackage.faqs))
        .filter(TripPackage.id == trip_id)
        .first()
    )
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source trip package not found")

    new_title = f"{source.title} (Copy)"
    cloned = TripPackage(
        trip_code=generate_trip_code(db, new_title),
        avatar_code=source.avatar_code,
        title=new_title,
        subtitle=source.subtitle,
        circuit_region=source.circuit_region,
        category=source.category,
        duration_days=source.duration_days,
        duration_nights=source.duration_nights,
        ex_location=source.ex_location,
        primary_sacred_node=source.primary_sacred_node,
        route_title=source.route_title,
        route_path=source.route_path,
        route_meta=source.route_meta,
        base_price=source.base_price,
        vip_price=source.vip_price,
        status="draft",
        inclusions_json=list(source.inclusions_json or []),
        exclusions_json=list(source.exclusions_json or []),
        meal_plan=source.meal_plan,
        cover_image_url=source.cover_image_url,
        cover_image_name=source.cover_image_name,
        gallery_json=list(source.gallery_json or []),
        video_assets_json=list(source.video_assets_json or []),
        ops_defaults_json=dict(source.ops_defaults_json or {}),
        booking_source_key=source.booking_source_key,
        created_by_id=current_admin.id,
    )
    db.add(cloned)
    db.flush()

    for d in source.itinerary_days:
        db.add(
            TripItineraryDay(
                trip_id=cloned.id,
                day_number=d.day_number,
                title=d.title,
                slots_json=list(d.slots_json or []),
            )
        )
    for f in source.faqs:
        db.add(
            TripFaq(
                trip_id=cloned.id,
                category=f.category,
                question=f.question,
                answer=f.answer,
                sort_order=f.sort_order,
            )
        )

    db.flush()
    db.refresh(cloned)
    pct, items = compute_setup_health(cloned)
    cloned.setup_health_percent = pct
    cloned.setup_health_json = items
    db.commit()
    db.refresh(cloned)
    return serialize_trip_detail(cloned)
