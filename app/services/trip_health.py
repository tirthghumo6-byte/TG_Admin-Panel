import re
import secrets
from typing import Any, Dict, List, Tuple
from sqlalchemy.orm import Session

from app.models.admin import TripPackage


def generate_avatar_code(title: str) -> str:
    words = [re.sub(r"[^A-Za-z0-9]", "", w) for w in title.split()]
    words = [w for w in words if w]
    if not words:
        return "TG"
    if len(words) == 1:
        return words[0][:3].upper()
    return (words[0][0] + words[1][0] + (words[2][0] if len(words) > 2 else "")).upper()[:3]


def generate_trip_code(db: Session, title: str) -> str:
    prefix = generate_avatar_code(title)[:2] or "TG"
    for _ in range(20):
        digits = "".join(str(secrets.randbelow(10)) for _ in range(2))
        code = f"#TG-{prefix}{digits}"
        if not db.query(TripPackage.id).filter(TripPackage.trip_code == code).first():
            return code
    return f"#TG-{secrets.token_hex(2).upper()}"


def generate_batch_code(trip_code: str, index: int = 1) -> str:
    clean = trip_code.replace("#", "").replace("TG-", "TRP-")
    return f"#{clean}-B{index:02d}"


def compute_setup_health(trip: TripPackage) -> Tuple[int, List[Dict[str, str]]]:
    """Compute wizard readiness audit percentage and checklist items."""
    basic_done = bool(
        trip.title
        and trip.circuit_region
        and trip.duration_days >= 1
        and trip.base_price
        and trip.base_price > 0
    )
    itinerary_done = bool(
        trip.itinerary_days
        and len(trip.itinerary_days) > 0
        and any(bool(day.slots_json) for day in trip.itinerary_days)
    )
    media_done = bool(trip.cover_image_url)
    faqs_done = bool(trip.faqs and len(trip.faqs) > 0)

    ops = trip.ops_defaults_json or {}
    has_batch_crew = any(b.leader_id and b.saarthi_id for b in (trip.batches or []))
    crew_done = bool((ops.get("leaderId") and ops.get("saarthiId")) or has_batch_crew)

    batches_done = bool(trip.batches and len(trip.batches) > 0)

    items = [
        {"key": "basic_info", "label": "Basic Title & Circuit", "status": "DONE" if basic_done else "PENDING"},
        {"key": "itinerary", "label": "Itinerary & Time Slots", "status": "DONE" if itinerary_done else "PENDING"},
        {"key": "media", "label": "Cover & Gallery Media", "status": "DONE" if media_done else "PENDING"},
        {"key": "faqs", "label": f"Pilgrim FAQs ({len(trip.faqs or [])})", "status": "DONE" if faqs_done else "PENDING"},
        {"key": "batches", "label": f"Departure Batches ({len(trip.batches or [])})", "status": "DONE" if batches_done else "PENDING"},
        {"key": "crew", "label": "Leader & Saarthi Allocations", "status": "DONE" if crew_done else "PENDING"},
    ]
    done_count = sum(1 for item in items if item["status"] == "DONE")
    percent = round((done_count / len(items)) * 100)
    return percent, items


def serialize_trip_detail(trip: TripPackage) -> Dict[str, Any]:
    percent, health_items = compute_setup_health(trip)
    return {
        "id": trip.id,
        "tripCode": trip.trip_code,
        "avatarCode": trip.avatar_code,
        "title": trip.title,
        "subtitle": trip.subtitle,
        "circuitRegion": trip.circuit_region,
        "category": trip.category,
        "durationDays": trip.duration_days,
        "durationNights": trip.duration_nights,
        "exLocation": trip.ex_location,
        "primarySacredNode": trip.primary_sacred_node,
        "routeTitle": trip.route_title,
        "routePath": trip.route_path,
        "routeMeta": trip.route_meta,
        "basePrice": trip.base_price,
        "vipPrice": trip.vip_price,
        "status": trip.status,
        "inclusions": trip.inclusions_json or [],
        "exclusions": trip.exclusions_json or [],
        "mealPlan": trip.meal_plan,
        "coverImageUrl": trip.cover_image_url,
        "coverImageName": trip.cover_image_name,
        "gallery": trip.gallery_json or [],
        "videos": trip.video_assets_json or [],
        "itinerary": [
            {
                "id": d.id,
                "day": d.day_number,
                "title": d.title,
                "slots": d.slots_json or [],
            }
            for d in (trip.itinerary_days or [])
        ],
        "faqs": [
            {
                "id": f.id,
                "category": f.category,
                "question": f.question,
                "answer": f.answer,
                "sortOrder": f.sort_order,
            }
            for f in (trip.faqs or [])
        ],
        "batches": [
            {
                "id": b.id,
                "batchCode": b.batch_code,
                "startDate": b.start_date.isoformat(),
                "endDate": b.end_date.isoformat(),
                "seasonLabel": b.season_label,
                "batchType": b.batch_type,
                "boardingPoint": b.boarding_point,
                "boardingTime": b.boarding_time,
                "totalSeats": b.total_seats,
                "bookedSeats": b.booked_seats,
                "waitlistCount": b.waitlist_count,
                "minPax": b.min_pax,
                "basePriceOverride": b.base_price_override,
                "vipPriceOverride": b.vip_price_override,
                "lifecycleStatus": b.lifecycle_status,
                "bookingStatus": b.booking_status,
                "leaderId": b.leader_id,
                "saarthiId": b.saarthi_id,
                "transportVendorId": b.transport_vendor_id,
                "hotelId": b.hotel_id,
                "legacyTrekDate": b.legacy_trek_date.isoformat() if b.legacy_trek_date else None,
            }
            for b in (trip.batches or [])
        ],
        "opsDefaults": trip.ops_defaults_json or {},
        "bookingSourceKey": trip.booking_source_key,
        "setupHealth": {
            "percent": percent,
            "items": health_items,
        },
        "publishedAt": trip.published_at,
        "createdAt": trip.created_at,
        "updatedAt": trip.updated_at,
    }
