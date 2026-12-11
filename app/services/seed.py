from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.admin import (
    AdminUser,
    BatchAttentionItem,
    BatchFieldUpdate,
    BatchPassenger,
    ComplianceBanner,
    HotelPartner,
    SaarthiGuide,
    TransportVendor,
    TripBatch,
    TripFaq,
    TripItineraryDay,
    TripLeader,
    TripPackage,
)
from app.services.trip_health import compute_setup_health


def seed_initial_data(db: Session, include_demo_trips: bool = True) -> None:
    """Idempotently seed default admin account, crew/vendors, and optional demo trips."""
    settings = get_settings()

    admin = db.query(AdminUser).filter(AdminUser.email == settings.DEFAULT_ADMIN_EMAIL).first()
    if not admin:
        admin = AdminUser(
            full_name=settings.DEFAULT_ADMIN_NAME,
            email=settings.DEFAULT_ADMIN_EMAIL,
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
            role="trip_manager",
            designation="HQ Operations Desk",
            is_active=True,
        )
        db.add(admin)
        db.flush()

    if not include_demo_trips or db.query(TripPackage.id).first() is not None:
        db.commit()
        return

    leaders = [
        TripLeader(full_name="Tenzing Rawat", phone="+91 97110 23412", status="active", specialty="Himalayan Yatra", rating=4.9),
        TripLeader(full_name="Anand Mishra", phone="+91 98390 12044", status="active", specialty="Kashi & Ayodhya", rating=4.9),
        TripLeader(full_name="Archit Jain", phone="+91 98260 55101", status="active", specialty="Central India Jyotirlinga", rating=4.8),
        TripLeader(full_name="Meenakshi Sharma", phone="+91 99104 33410", status="active", specialty="Ganga Circuits", rating=4.9),
        TripLeader(full_name="Priya Sen", phone="+91 97550 88211", status="on_leave", specialty="Heritage & Sangam", rating=4.7),
        TripLeader(full_name="Vikas Pandey", phone="+91 98112 77320", status="active", specialty="Sacred River Circuit", rating=4.9),
    ]
    db.add_all(leaders)
    db.flush()

    saarthis = [
        SaarthiGuide(full_name="Pt. Shivam Joshi", phone="+91 94120 55431", specialty="Jyotirlinga & Temple Rituals", city="Ujjain", status="active", is_verified=True, rating=4.9),
        SaarthiGuide(full_name="Pt. Satyanarayan Tripathi", phone="+91 94152 66120", specialty="Varanasi Vedic Scholar", city="Varanasi", status="active", is_verified=True, rating=5.0),
        SaarthiGuide(full_name="Shri Govind Pathak", phone="+91 94250 11223", specialty="Satpura & Narmada Lore", city="Bhopal", status="active", is_verified=True, rating=4.8),
        SaarthiGuide(full_name="Pt. Gyaneshwar Shastri", phone="+91 94150 99812", specialty="Ganga Aarti & Kashi", city="Varanasi", status="active", is_verified=True, rating=5.0),
    ]
    db.add_all(saarthis)
    db.flush()

    vendors = [
        TransportVendor(name="Narmada Travels", vehicle_type="Volvo AC Coach", vehicle_number="MP-09-FA-8812", driver_name="Ramesh Verma", driver_phone="+91 98261 44120", driver_kyc_verified=True, seat_capacity=25),
        TransportVendor(name="Garhwal Himalayan Fleet", vehicle_type="2x2 BharatBenz VIP Coach", vehicle_number="UK-07-PA-9912", driver_name="Suresh Negi", driver_phone="+91 97580 11200", driver_kyc_verified=True, seat_capacity=24),
        TransportVendor(name="Kashi Executive Coaches", vehicle_type="BharatBenz Executive Coach", vehicle_number="UP-65-AX-9910", driver_name="Ramsevak Yadav", driver_phone="+91 94150 22091", driver_kyc_verified=True, seat_capacity=30),
        TransportVendor(name="Satpura Tempo Fleet", vehicle_type="Tempo Traveller", vehicle_number=None, driver_name=None, driver_phone=None, driver_kyc_verified=False, seat_capacity=20),
    ]
    db.add_all(vendors)
    db.flush()

    hotels = [
        HotelPartner(name="Deluxe Alpine Cottages Guptkashi", city="Guptkashi", tier="Deluxe", contact_phone="+91 94120 11888", room_capacity=14),
        HotelPartner(name="Hotel Kanha Shyam", city="Prayagraj", tier="Executive", contact_phone="+91 532 256 0123", room_capacity=20),
        HotelPartner(name="Avantika Heritage Inn", city="Ujjain", tier="Standard", contact_phone="+91 734 251 9900", room_capacity=16),
        HotelPartner(name="Satpura Pine Retreat", city="Pachmarhi", tier="Deluxe", contact_phone="+91 7578 252 100", room_capacity=12),
    ]
    db.add_all(hotels)
    db.flush()

    today = date.today()
    now = datetime.now(timezone.utc)

    # 1. Ujjain & Omkareshwar (Linked to legacy ujjain_omkareshwar_trip)
    trip_ujjain = TripPackage(
        trip_code="#TG-UJ89",
        avatar_code="UJN",
        title="Ujjain & Omkareshwar Holy Dip & Jyotirlinga Batch",
        subtitle="Spiritual Pilgrimage to Mahakaleshwar & Sacred Narmada Ghats",
        circuit_region="Central India Jyotirlinga",
        category="Temple Circuits",
        duration_days=2,
        duration_nights=1,
        ex_location="Ex-Indore Junction",
        primary_sacred_node="Mahakaleshwar & Omkareshwar",
        route_title="Ujjain Jyotirlinga Circuit",
        route_path="Indore -> Ujjain -> Omkareshwar",
        route_meta="2 Temple Passes · Volvo AC Coach",
        base_price=4999,
        vip_price=7499,
        status="published",
        inclusions_json=["Volvo AC Transfers", "Sattvik Meals", "Sugam Darshan Assistance", "Saarthi Guide"],
        exclusions_json=["Personal Temple Offerings", "Travel Insurance"],
        meal_plan="Pure Sattvik Veg (Breakfast & Dinner)",
        cover_image_url="https://images.tirthghumo.in/ujjain-mahakal-cover.webp",
        cover_image_name="Ujjain_Mahakal_Ghat_Sunset_Aarti.webp",
        ops_defaults_json={"leaderId": leaders[2].id, "saarthiId": saarthis[0].id, "transportVendorId": vendors[0].id, "hotelId": hotels[2].id},
        booking_source_key="ujjain_omkareshwar",
        created_by_id=admin.id,
        published_at=now - timedelta(days=20),
    )
    db.add(trip_ujjain)
    db.flush()
    db.add_all([
        TripItineraryDay(trip_id=trip_ujjain.id, day_number=1, title="Day 1: Mahakaleshwar & Shipra Aarti", slots_json=[{"time": "06:00 AM", "title": "Departure from Indore Junction", "desc": "Coach boarding and sacred sankalp"}]),
        TripItineraryDay(trip_id=trip_ujjain.id, day_number=2, title="Day 2: Omkareshwar Narmada Parikrama", slots_json=[{"time": "07:00 AM", "title": "Omkareshwar Darshan", "desc": "Guided VIP darshan and return to Indore"}]),
        TripFaq(trip_id=trip_ujjain.id, category="Darshan & Access", question="What is the mandatory dress code for Mahakaleshwar Bhasma Aarti?", answer="For male devotees, traditional Sola / Dhoti without stitching is mandatory. Female devotees must wear traditional Saree.", sort_order=1),
    ])

    # 2. Kedarnath Heli-Trek (Upcoming)
    trip_ked = TripPackage(
        trip_code="#TRP-KED-2414",
        avatar_code="KED",
        title="Kedarnath Heli-Trek & Tungnath Sacred Circuit",
        subtitle="Guided Himalayan Jyotirlinga Expedition with Biometric Clearance",
        circuit_region="Himalayan Yatra",
        category="Himalayan",
        duration_days=7,
        duration_nights=6,
        ex_location="Haridwar Junction",
        primary_sacred_node="Kedarnath & Tungnath",
        route_title="Kedarnath Base",
        route_path="Haridwar -> Guptkashi -> Kedarnath Base",
        route_meta="Altitude: 3,583m · 3 Temple Passes",
        base_price=18999,
        vip_price=26999,
        status="published",
        inclusions_json=["2x2 BharatBenz VIP Coach", "Alpine Cottages", "Biometric Yatra Pass", "Sattvik Meals"],
        exclusions_json=["Helicopter Shuttle Upgrades"],
        meal_plan="Sattvik Veg Meals",
        cover_image_url="https://images.tirthghumo.in/kedarnath-cover.webp",
        cover_image_name="Kedarnath_Sunrise_Temple.webp",
        ops_defaults_json={"leaderId": leaders[0].id, "saarthiId": saarthis[0].id, "transportVendorId": vendors[1].id, "hotelId": hotels[0].id},
        created_by_id=admin.id,
        published_at=now - timedelta(days=30),
    )
    db.add(trip_ked)
    db.flush()
    db.add(TripItineraryDay(trip_id=trip_ked.id, day_number=1, title="Day 1: Haridwar to Guptkashi", slots_json=[{"time": "06:30 AM", "title": "Coach Boarding at Haridwar Junction", "desc": "Morning Ganga Sankalp & departure"}]))

    # 3. Kashi Vishwanath & Ayodhya (Ongoing & Completed)
    trip_kashi = TripPackage(
        trip_code="#TRP-KAS-2408",
        avatar_code="KAS",
        title="Kashi Vishwanath & Ayodhya Ram Mandir Divine Trail",
        subtitle="Sacred River & Heritage Circuit across Varanasi, Prayagraj & Ayodhya",
        circuit_region="Temple Circuits",
        category="Sacred River & Heritage",
        duration_days=5,
        duration_nights=4,
        ex_location="Ex-Varanasi",
        primary_sacred_node="Kashi Vishwanath & Ram Janmabhoomi",
        route_title="Purvanchal Circuit",
        route_path="Varanasi -> Prayagraj -> Ayodhya",
        route_meta="VIP Bajra Boat · Sugam Darshan",
        base_price=12499,
        vip_price=16999,
        status="published",
        inclusions_json=["Executive Coach", "Hotel Kanha Shyam", "VIP Ganga Aarti Bajra"],
        exclusions_json=["Air/Rail Tickets"],
        meal_plan="Pure Veg Sattvik",
        cover_image_url="https://images.tirthghumo.in/kashi-cover.webp",
        cover_image_name="Kashi_Ganga_Aarti.webp",
        ops_defaults_json={"leaderId": leaders[1].id, "saarthiId": saarthis[1].id, "transportVendorId": vendors[2].id, "hotelId": hotels[1].id},
        created_by_id=admin.id,
        published_at=now - timedelta(days=45),
    )
    db.add(trip_kashi)
    db.flush()
    db.add(TripItineraryDay(trip_id=trip_kashi.id, day_number=1, title="Day 1: Kashi Vishwanath Corridor", slots_json=[{"time": "05:00 PM", "title": "Dashashwamedh Ganga Aarti", "desc": "Private bajra boat viewing"}]))

    # 4. Pachmarhi Satpura Spiritual Retreat (Warning triage)
    trip_pachmarhi = TripPackage(
        trip_code="#TG-PM03",
        avatar_code="PAC",
        title="Pachmarhi Satpura Spiritual Retreat & Caves",
        subtitle="Jata Shankar, Pandav Caves & Dhoopgarh Sunset",
        circuit_region="Central India",
        category="Central India",
        duration_days=3,
        duration_nights=2,
        ex_location="Ex-Bhopal",
        primary_sacred_node="Jata Shankar & Chauragarh",
        route_title="Jata Shankar Circuit",
        route_path="Bhopal -> Pipariya -> Pachmarhi",
        route_meta="Forest Permits Approved · Tempo Traveller",
        base_price=6499,
        vip_price=8999,
        status="published",
        booking_source_key="pachmarhi",
        created_by_id=admin.id,
        published_at=now - timedelta(days=15),
    )
    db.add(trip_pachmarhi)
    db.flush()

    # 5. Draft trip
    trip_draft = TripPackage(
        trip_code="#TG-CH12",
        avatar_code="CHD",
        title="Chardham Autumn Special Yatra Draft",
        subtitle="Yamunotri, Gangotri, Kedarnath & Badrinath 11-Day Circuit",
        circuit_region="Himalayan",
        category="Himalayan",
        duration_days=11,
        duration_nights=10,
        ex_location="Ex-Dehradun",
        primary_sacred_node="Badrinath Dham",
        route_title="Chardham Circuit",
        route_path="Dehradun -> Barkot -> Uttarkashi -> Guptkashi -> Joshimath",
        base_price=32999,
        vip_price=44999,
        status="draft",
        created_by_id=admin.id,
    )
    db.add(trip_draft)
    db.flush()

    # Compute setup health for all packages
    for pkg in [trip_ujjain, trip_ked, trip_kashi, trip_pachmarhi, trip_draft]:
        db.refresh(pkg)
        pct, items = compute_setup_health(pkg)
        pkg.setup_health_percent = pct
        pkg.setup_health_json = items

    # Batches
    b_ujjain = TripBatch(
        trip_id=trip_ujjain.id,
        batch_code="#TG-UJ89-B01",
        start_date=today + timedelta(days=1),
        end_date=today + timedelta(days=2),
        season_label="2026 Winter",
        boarding_point="Indore Junction",
        boarding_time="06:00 AM IST",
        total_seats=25,
        booked_seats=24,
        lifecycle_status="upcoming",
        booking_status="closed",
        leader_id=None,  # Triggers Critical Attention: No Trip Leader assigned!
        leader_confirmed=False,
        saarthi_id=saarthis[0].id,
        saarthi_confirmed=True,
        transport_vendor_id=vendors[0].id,
        vehicle_label="Volvo AC Coach #MP-09-FA-8812",
        driver_name="Ramesh Verma",
        driver_phone="+91 98261 44120",
        transport_verified=True,
        hotel_id=hotels[2].id,
        hotel_label="Avantika Heritage Inn",
        biometrics_cleared_count=24,
        passes_status="Bhasma Aarti Tokens Confirmed",
        manifest_verified=True,
        activity_status="alert",
        activity_label="Leader Assignment Pending",
    )

    b_pachmarhi = TripBatch(
        trip_id=trip_pachmarhi.id,
        batch_code="#TG-PM03-B01",
        start_date=today + timedelta(days=3),
        end_date=today + timedelta(days=5),
        season_label="2026 Winter",
        boarding_point="Bhopal Rani Kamlapati",
        boarding_time="05:30 AM IST",
        total_seats=20,
        booked_seats=18,
        lifecycle_status="upcoming",
        booking_status="open",
        leader_id=leaders[0].id,
        leader_confirmed=True,
        saarthi_id=saarthis[2].id,
        saarthi_confirmed=True,
        transport_vendor_id=vendors[3].id,
        vehicle_label="Tempo Traveller (Plate Pending)",
        transport_verified=False,
        hotel_id=hotels[3].id,
        hotel_label="Satpura Pine Retreat",
        biometrics_cleared_count=16,
        passes_status="Forest permits approved",
        manifest_verified=False,
        activity_status="alert",
        activity_label="Transport KYC Pending",
    )

    b_ked = TripBatch(
        trip_id=trip_ked.id,
        batch_code="#TRP-KED-2414",
        start_date=today + timedelta(days=4),
        end_date=today + timedelta(days=10),
        season_label="2026 Winter",
        boarding_point="Haridwar Junction",
        boarding_time="06:30 AM IST",
        total_seats=24,
        booked_seats=22,
        waitlist_count=1,
        lifecycle_status="upcoming",
        booking_status="filling_fast",
        leader_id=leaders[0].id,
        leader_confirmed=True,
        saarthi_id=saarthis[0].id,
        saarthi_confirmed=True,
        transport_vendor_id=vendors[1].id,
        vehicle_label="2x2 BharatBenz VIP Coach #UK-07-PA-9912",
        driver_name="Suresh Negi",
        driver_phone="+91 97580 11200",
        transport_verified=True,
        hotel_id=hotels[0].id,
        hotel_label="Deluxe Alpine Cottages Guptkashi",
        biometrics_cleared_count=22,
        passes_status="22 VIP Passes Confirmed",
        manifest_verified=True,
        activity_status="success",
        activity_label="Biometrics 100% Cleared",
    )

    b_kashi_live = TripBatch(
        trip_id=trip_kashi.id,
        batch_code="#TRP-KAS-2408",
        start_date=today - timedelta(days=1),
        end_date=today + timedelta(days=3),
        season_label="2026 Winter",
        boarding_point="Varanasi Cantt",
        boarding_time="06:00 AM IST",
        total_seats=30,
        booked_seats=30,
        lifecycle_status="ongoing",
        booking_status="sold_out",
        leader_id=leaders[1].id,
        leader_confirmed=True,
        saarthi_id=saarthis[1].id,
        saarthi_confirmed=True,
        transport_vendor_id=vendors[2].id,
        vehicle_label="BharatBenz Executive Coach #UP-65-AX-9910",
        driver_name="Ramsevak Yadav",
        driver_phone="+91 94150 22091",
        transport_verified=True,
        hotel_id=hotels[1].id,
        hotel_label="Hotel Kanha Shyam, Prayagraj",
        biometrics_cleared_count=30,
        passes_status="All Passes Active",
        manifest_verified=True,
        current_day=2,
        live_status_label="En Route to Ayodhya",
        current_location="Prayagraj Triveni Sangam",
        next_destination="Ayodhya Saryu Ghat",
        next_eta="ETA: 17:30 IST",
        weather_condition="Clear, 28C",
        pax_accounted=30,
        vitals_summary="All pilgrims fit · No medical incidents reported",
        last_gps_ping_at=now - timedelta(minutes=14),
        activity_status="live",
        activity_label="Day 2 In-Transit · Prayagraj",
    )

    b_kashi_completed = TripBatch(
        trip_id=trip_kashi.id,
        batch_code="#TRP-KAS-2311",
        start_date=today - timedelta(days=60),
        end_date=today - timedelta(days=55),
        season_label="2026 Autumn",
        boarding_point="Varanasi Cantt",
        boarding_time="06:00 AM IST",
        total_seats=32,
        booked_seats=32,
        lifecycle_status="completed",
        booking_status="closed",
        leader_id=leaders[5].id,
        leader_confirmed=True,
        saarthi_id=saarthis[3].id,
        saarthi_confirmed=True,
        transport_vendor_id=vendors[2].id,
        vehicle_label="BharatBenz Executive Coach #UP-65-AX-9910",
        transport_verified=True,
        biometrics_cleared_count=32,
        manifest_verified=True,
        avg_rating=4.96,
        review_count=31,
        highlighted_review="Flawless arrangements for our senior citizen group. The VIP bajra boat darshan was deeply moving.",
        leader_rating=4.9,
        saarthi_rating=5.0,
        gross_revenue_inr=1980000,
        vendor_cost_inr=636000,
        net_revenue_inr=1344000,
        settlement_status="cleared",
        activity_status="success",
        activity_label="P&L Audited & Cleared",
    )

    db.add_all([b_ujjain, b_pachmarhi, b_ked, b_kashi_live, b_kashi_completed])
    db.flush()

    # Attention items
    db.add_all([
        BatchAttentionItem(
            batch_id=b_ujjain.id,
            severity="critical",
            issue_description="No Trip Leader assigned · Coach departure from Indore Junction in 18 hrs",
            action_type="assign_leader",
            action_label="Assign Leader Now",
            is_resolved=False,
        ),
        BatchAttentionItem(
            batch_id=b_pachmarhi.id,
            severity="warning",
            issue_description="Transport information incomplete · Tempo Traveller vehicle plate & driver KYC missing",
            action_type="update_transport",
            action_label="Update Transport",
            is_resolved=False,
        ),
        BatchAttentionItem(
            batch_id=b_ked.id,
            severity="warning",
            issue_description="2 passenger biometric documents awaiting final portal verification",
            action_type="verify_manifest",
            action_label="Verify Manifest",
            is_resolved=False,
        ),
        BatchAttentionItem(
            batch_id=b_kashi_completed.id,
            severity="warning",
            issue_description="Vendor settlement invoice verified and archived",
            action_type="view_checklist",
            action_label="View Checklist",
            is_resolved=True,
            resolved_at=now - timedelta(days=50),
            resolved_by_id=admin.id,
        ),
    ])

    # Field updates for live batch
    db.add_all([
        BatchFieldUpdate(
            batch_id=b_kashi_live.id,
            author_name="Anand Mishra",
            author_role="Trip Leader",
            update_type="milestone",
            message="Holy Snan & Sankalp completed at Triveni Sangam. Group boarded coach for Ayodhya.",
            created_at=now - timedelta(minutes=45),
        ),
        BatchFieldUpdate(
            batch_id=b_kashi_live.id,
            author_name="Anand Mishra",
            author_role="Trip Leader",
            update_type="checkin",
            message="Breakfast completed at Hotel Kanha Shyam, Prayagraj. All 30 pilgrims accounted for.",
            created_at=now - timedelta(hours=3),
        ),
    ])

    # Passengers for Kedarnath upcoming batch
    db.add_all([
        BatchPassenger(
            batch_id=b_ked.id,
            full_name="Raghavendra Kulkarni",
            age=58,
            gender="Male",
            phone="+91 98201 11223",
            email="raghav.k@example.com",
            seat_allocation="Coach A - Seat 01",
            pickup_location="Haridwar Junction",
            special_assistance="Senior Citizen - Lower Berth",
            biometric_status="cleared",
            booking_ref="TG-BK-2414-01",
        ),
        BatchPassenger(
            batch_id=b_ked.id,
            full_name="Sunita Devi Sharma",
            age=54,
            gender="Female",
            phone="+91 98201 11224",
            email="sunita.s@example.com",
            seat_allocation="Coach A - Seat 02",
            pickup_location="Haridwar Junction",
            special_assistance="Pure Jain Meal",
            biometric_status="cleared",
            booking_ref="TG-BK-2414-02",
        ),
        BatchPassenger(
            batch_id=b_ked.id,
            full_name="Aarav Malhotra",
            age=29,
            gender="Male",
            phone="+91 98111 44556",
            email="aarav.m@example.com",
            seat_allocation="Coach A - Seat 03",
            pickup_location="Rishikesh",
            special_assistance=None,
            biometric_status="pending",
            booking_ref="TG-BK-2414-03",
        ),
    ])

    # Compliance banner
    db.add(
        ComplianceBanner(
            title="Kedarnath & Badrinath Biometric Clearance Portal Open",
            badge_text="Mandatory Yatra Reg #2026",
            description="All pilgrim manifests for departures within 7 days must complete the portal synchronization by 18:00 IST today.",
            pending_count=3,
            severity="warning",
            action_url="/admin/upcoming-trips",
            is_dismissed=False,
        )
    )

    db.commit()
