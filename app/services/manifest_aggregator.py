from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.admin import BatchPassenger, TripBatch
from app.models.legacy import (
    ODT,
    ODT1,
    ChotaPachmarhi,
    ChotaPachmarhiTraveller,
    HeritageTraveller,
    HeritageTrip,
    ManaliTripBooking,
    ManaliTripPassenger,
    ODTTraveller,
    Pachmarhi,
    PachmarhiTraveller,
    Rishikesh_Haridwar,
    Tamia,
    UjjainOmkareshwarTraveller,
    UjjainOmkareshwarTrip,
)

LEGACY_BOOKING_SOURCES = [
    {"id": "ujjain_omkareshwar", "label": "Ujjain & Omkareshwar (ujjain_omkareshwar_trip)"},
    {"id": "chota_pachmarhi", "label": "Chota Pachmarhi (chota_pachmarhi)"},
    {"id": "pachmarhi", "label": "Pachmarhi Expedition (pachmarhi)"},
    {"id": "heritage", "label": "Heritage Trip (heritage_trip)"},
    {"id": "odt", "label": "One Day Trek / ODT (odt_bookings1)"},
    {"id": "manali", "label": "Manali Trip (manali_trip_booking)"},
    {"id": "tamia", "label": "Tamia Trip (tamia)"},
    {"id": "rishikesh_haridwar", "label": "Rishikesh & Haridwar (rishikesh_haridwar)"},
]


def _safe_query_legacy_passengers(db: Session, source_key: Optional[str], trek_date=None) -> List[Dict[str, Any]]:
    """Read confirmed/submitted travellers from the existing per-trip Supabase tables."""
    if not source_key:
        return []

    rows: List[Dict[str, Any]] = []
    try:
        if source_key == "ujjain_omkareshwar":
            q = db.query(UjjainOmkareshwarTrip, UjjainOmkareshwarTraveller).join(
                UjjainOmkareshwarTraveller, UjjainOmkareshwarTraveller.booking_id == UjjainOmkareshwarTrip.id
            )
            if trek_date:
                q = q.filter(UjjainOmkareshwarTrip.trek_date == trek_date)
            for booking, tr in q.all():
                rows.append({
                    "id": f"legacy-ujn-{tr.id}",
                    "fullName": tr.full_name,
                    "age": tr.age,
                    "gender": tr.gender,
                    "seatOrFleetAllocation": tr.pick_up_loc,
                    "phone": tr.contact_number,
                    "email": tr.email_address,
                    "specialAssistance": tr.medical_details or None,
                    "biometricStatus": "cleared" if booking.status == "confirmed" else "pending",
                    "source": "legacy",
                })
        elif source_key == "chota_pachmarhi":
            q = db.query(ChotaPachmarhi, ChotaPachmarhiTraveller).join(
                ChotaPachmarhiTraveller, ChotaPachmarhiTraveller.booking_id == ChotaPachmarhi.id
            )
            if trek_date:
                q = q.filter(ChotaPachmarhi.trek_date == trek_date)
            for booking, tr in q.all():
                rows.append({
                    "id": f"legacy-cp-{tr.id}",
                    "fullName": tr.full_name,
                    "age": tr.age,
                    "gender": tr.gender,
                    "seatOrFleetAllocation": tr.pick_up_loc,
                    "phone": tr.contact_number,
                    "email": tr.email_address,
                    "specialAssistance": tr.medical_details or None,
                    "biometricStatus": "cleared" if booking.status == "confirmed" else "pending",
                    "source": "legacy",
                })
        elif source_key == "pachmarhi":
            q = db.query(Pachmarhi, PachmarhiTraveller).join(
                PachmarhiTraveller, PachmarhiTraveller.booking_id == Pachmarhi.id
            )
            for booking, tr in q.all():
                rows.append({
                    "id": f"legacy-pm-{tr.id}",
                    "fullName": tr.full_name,
                    "age": tr.age,
                    "gender": tr.gender,
                    "seatOrFleetAllocation": tr.pick_up_loc,
                    "phone": tr.contact_number,
                    "email": tr.email_address,
                    "specialAssistance": tr.medical_details or None,
                    "biometricStatus": "cleared" if tr.id_image else "pending",
                    "source": "legacy",
                })
        elif source_key == "heritage":
            q = db.query(HeritageTrip, HeritageTraveller).join(
                HeritageTraveller, HeritageTraveller.booking_id == HeritageTrip.id
            )
            if trek_date:
                q = q.filter(HeritageTrip.trek_date == trek_date)
            for booking, tr in q.all():
                rows.append({
                    "id": f"legacy-her-{tr.id}",
                    "fullName": tr.full_name,
                    "age": tr.age,
                    "gender": tr.gender,
                    "seatOrFleetAllocation": tr.pick_up_loc,
                    "phone": tr.contact_number,
                    "email": tr.email_address,
                    "specialAssistance": tr.medical_details or None,
                    "biometricStatus": "cleared" if booking.status == "confirmed" else "pending",
                    "source": "legacy",
                })
        elif source_key == "odt":
            q = db.query(ODT1, ODTTraveller).join(ODTTraveller, ODTTraveller.booking_id == ODT1.id)
            if trek_date:
                q = q.filter(ODT1.trek_date == trek_date)
            for booking, tr in q.all():
                rows.append({
                    "id": f"legacy-odt1-{tr.id}",
                    "fullName": tr.full_name,
                    "age": tr.age,
                    "gender": tr.gender,
                    "seatOrFleetAllocation": tr.pick_up_loc,
                    "phone": tr.contact_number,
                    "email": tr.email_address,
                    "specialAssistance": tr.medical_details or None,
                    "biometricStatus": "cleared" if booking.status == "confirmed" else "pending",
                    "source": "legacy",
                })
            for solo in db.query(ODT).all():
                rows.append({
                    "id": f"legacy-odt-{solo.id}",
                    "fullName": solo.full_name,
                    "age": solo.age,
                    "gender": solo.gender,
                    "seatOrFleetAllocation": solo.pick_up_loc,
                    "phone": solo.contact_number,
                    "email": solo.email_address,
                    "specialAssistance": solo.medical_details or None,
                    "biometricStatus": "pending",
                    "source": "legacy",
                })
        elif source_key == "manali":
            for booking in db.query(ManaliTripBooking).all():
                rows.append({
                    "id": f"legacy-manali-b-{booking.id}",
                    "fullName": booking.full_name,
                    "age": booking.age,
                    "gender": booking.gender,
                    "seatOrFleetAllocation": booking.train_type,
                    "phone": booking.contact_number,
                    "email": booking.email,
                    "specialAssistance": booking.medical_detail or booking.special_request,
                    "biometricStatus": "cleared" if booking.id_image_url else "pending",
                    "source": "legacy",
                })
                for p in booking.passengers:
                    rows.append({
                        "id": f"legacy-manali-p-{p.id}",
                        "fullName": p.full_name,
                        "age": p.age,
                        "gender": p.gender,
                        "seatOrFleetAllocation": p.train_type,
                        "phone": p.contact_number,
                        "email": booking.email,
                        "specialAssistance": None,
                        "biometricStatus": "pending",
                        "source": "legacy",
                    })
        elif source_key == "tamia":
            for rec in db.query(Tamia).all():
                rows.append({
                    "id": f"legacy-tamia-{rec.id}",
                    "fullName": rec.full_name,
                    "age": rec.age,
                    "gender": rec.gender,
                    "seatOrFleetAllocation": rec.mode_of_transport,
                    "phone": rec.contact_number,
                    "email": rec.email_address,
                    "specialAssistance": rec.medical_details or rec.special_request,
                    "biometricStatus": "cleared" if rec.id_image else "pending",
                    "source": "legacy",
                })
        elif source_key == "rishikesh_haridwar":
            for rec in db.query(Rishikesh_Haridwar).all():
                rows.append({
                    "id": f"legacy-rh-{rec.id}",
                    "fullName": rec.full_name,
                    "age": rec.age,
                    "gender": rec.gender,
                    "seatOrFleetAllocation": rec.mode_of_transport,
                    "phone": rec.contact_number,
                    "email": rec.email_address,
                    "specialAssistance": rec.medical_details or rec.special_request,
                    "biometricStatus": "cleared" if rec.id_image else "pending",
                    "source": "legacy",
                })
    except Exception:
        # In case a subset of legacy tables does not exist in a fresh DB environment
        return rows
    return rows


def get_batch_manifest(db: Session, batch: TripBatch) -> List[Dict[str, Any]]:
    """Return merged manifest from admin batch_passengers and linked legacy booking tables."""
    admin_passengers = (
        db.query(BatchPassenger)
        .filter(BatchPassenger.batch_id == batch.id)
        .order_by(BatchPassenger.id.asc())
        .all()
    )
    manifest: List[Dict[str, Any]] = [
        {
            "id": p.id,
            "fullName": p.full_name,
            "age": p.age,
            "gender": p.gender,
            "seatOrFleetAllocation": p.seat_allocation or p.pickup_location or "Assigned Coach",
            "phone": p.phone,
            "email": p.email,
            "specialAssistance": p.special_assistance,
            "biometricStatus": p.biometric_status,
            "source": "batch",
        }
        for p in admin_passengers
    ]

    source_key = batch.trip.booking_source_key if batch.trip else None
    if source_key:
        manifest.extend(_safe_query_legacy_passengers(db, source_key, batch.legacy_trek_date))
    return manifest
