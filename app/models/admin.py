from datetime import datetime, timezone
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdminUser(Base):
    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="trip_manager", nullable=False)
    designation = Column(String(120), default="HQ Operations Desk", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TripLeader(Base):
    __tablename__ = "trip_leaders"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    phone = Column(String(20), nullable=False)
    email = Column(String(255), nullable=True)
    status = Column(String(30), default="active", nullable=False)  # active | on_leave | inactive
    specialty = Column(String(120), nullable=True)
    rating = Column(Float, default=4.8, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SaarthiGuide(Base):
    __tablename__ = "saarthi_guides"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    phone = Column(String(20), nullable=False)
    email = Column(String(255), nullable=True)
    specialty = Column(String(150), nullable=True)
    city = Column(String(80), nullable=True)
    status = Column(String(30), default="active", nullable=False)  # active | on_leave | inactive
    is_verified = Column(Boolean, default=True, nullable=False)
    rating = Column(Float, default=4.9, nullable=False)
    saarthi_form_id = Column(Integer, ForeignKey("saarthi_form.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TransportVendor(Base):
    __tablename__ = "transport_vendors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    vehicle_type = Column(String(120), nullable=False)
    vehicle_number = Column(String(50), nullable=True)
    driver_name = Column(String(120), nullable=True)
    driver_phone = Column(String(20), nullable=True)
    driver_kyc_verified = Column(Boolean, default=True, nullable=False)
    seat_capacity = Column(Integer, default=24, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class HotelPartner(Base):
    __tablename__ = "hotel_partners"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(180), nullable=False)
    city = Column(String(100), nullable=False)
    tier = Column(String(60), default="Standard", nullable=False)
    contact_phone = Column(String(20), nullable=True)
    room_capacity = Column(Integer, default=20, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class TripPackage(Base):
    __tablename__ = "trip_packages"

    id = Column(Integer, primary_key=True, index=True)
    trip_code = Column(String(40), unique=True, nullable=False, index=True)
    avatar_code = Column(String(8), nullable=False, default="TG")
    title = Column(String(220), nullable=False)
    subtitle = Column(String(300), nullable=True)
    circuit_region = Column(String(120), nullable=False, default="Central India")
    category = Column(String(120), nullable=False, default="Temple Circuits")
    duration_days = Column(Integer, nullable=False, default=2)
    duration_nights = Column(Integer, nullable=False, default=1)
    ex_location = Column(String(150), nullable=True)
    primary_sacred_node = Column(String(180), nullable=True)

    route_title = Column(String(160), nullable=True)
    route_path = Column(String(255), nullable=True)
    route_meta = Column(String(255), nullable=True)

    base_price = Column(Integer, nullable=False, default=0)
    vip_price = Column(Integer, nullable=True)

    status = Column(String(30), nullable=False, default="draft", index=True)  # draft | published | archived

    inclusions_json = Column(JSON, nullable=False, default=list)
    exclusions_json = Column(JSON, nullable=False, default=list)
    meal_plan = Column(String(150), nullable=True)

    cover_image_url = Column(Text, nullable=True)
    cover_image_name = Column(String(255), nullable=True)
    gallery_json = Column(JSON, nullable=False, default=list)
    video_assets_json = Column(JSON, nullable=False, default=list)

    ops_defaults_json = Column(JSON, nullable=False, default=dict)
    booking_source_key = Column(String(60), nullable=True, index=True)

    setup_health_percent = Column(Integer, nullable=False, default=0)
    setup_health_json = Column(JSON, nullable=False, default=list)

    created_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=utcnow, nullable=False)

    itinerary_days = relationship(
        "TripItineraryDay",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripItineraryDay.day_number",
    )
    faqs = relationship(
        "TripFaq",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripFaq.sort_order",
    )
    batches = relationship(
        "TripBatch",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripBatch.start_date",
    )


class TripItineraryDay(Base):
    __tablename__ = "trip_itinerary_days"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trip_packages.id", ondelete="CASCADE"), nullable=False, index=True)
    day_number = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    slots_json = Column(JSON, nullable=False, default=list)

    trip = relationship("TripPackage", back_populates="itinerary_days")


class TripFaq(Base):
    __tablename__ = "trip_faqs"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trip_packages.id", ondelete="CASCADE"), nullable=False, index=True)
    category = Column(String(80), nullable=False, default="Darshan & Access")
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    trip = relationship("TripPackage", back_populates="faqs")


class TripBatch(Base):
    __tablename__ = "trip_batches"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(Integer, ForeignKey("trip_packages.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_code = Column(String(40), unique=True, nullable=False, index=True)

    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False)
    season_label = Column(String(60), nullable=True)
    batch_type = Column(String(60), default="Fixed Departure", nullable=False)

    boarding_point = Column(String(180), nullable=True)
    boarding_time = Column(String(40), nullable=True)

    total_seats = Column(Integer, nullable=False, default=24)
    booked_seats = Column(Integer, nullable=False, default=0)
    waitlist_count = Column(Integer, nullable=False, default=0)
    min_pax = Column(Integer, nullable=False, default=10)

    base_price_override = Column(Integer, nullable=True)
    vip_price_override = Column(Integer, nullable=True)

    # scheduled | upcoming | ongoing | completed | cancelled
    lifecycle_status = Column(String(30), nullable=False, default="upcoming", index=True)
    # open | filling_fast | sold_out | closed
    booking_status = Column(String(30), nullable=False, default="open", index=True)

    leader_id = Column(Integer, ForeignKey("trip_leaders.id", ondelete="SET NULL"), nullable=True)
    leader_confirmed = Column(Boolean, default=True, nullable=False)
    saarthi_id = Column(Integer, ForeignKey("saarthi_guides.id", ondelete="SET NULL"), nullable=True)
    saarthi_confirmed = Column(Boolean, default=True, nullable=False)

    transport_vendor_id = Column(Integer, ForeignKey("transport_vendors.id", ondelete="SET NULL"), nullable=True)
    vehicle_label = Column(String(180), nullable=True)
    driver_name = Column(String(120), nullable=True)
    driver_phone = Column(String(20), nullable=True)
    transport_verified = Column(Boolean, default=False, nullable=False)

    hotel_id = Column(Integer, ForeignKey("hotel_partners.id", ondelete="SET NULL"), nullable=True)
    hotel_label = Column(String(180), nullable=True)

    biometrics_cleared_count = Column(Integer, nullable=False, default=0)
    passes_status = Column(String(120), nullable=True)
    manifest_verified = Column(Boolean, default=False, nullable=False)

    # Ongoing telemetry fields
    current_day = Column(Integer, nullable=False, default=1)
    live_status_label = Column(String(120), nullable=True)
    current_location = Column(String(180), nullable=True)
    next_destination = Column(String(180), nullable=True)
    next_eta = Column(String(60), nullable=True)
    weather_condition = Column(String(100), nullable=True)
    pax_accounted = Column(Integer, nullable=False, default=0)
    vitals_summary = Column(String(200), nullable=True)
    last_gps_ping_at = Column(DateTime(timezone=True), nullable=True)

    # All-trips table activity indicator
    activity_status = Column(String(20), nullable=False, default="info")  # success | info | live | alert
    activity_label = Column(String(160), nullable=True)
    activity_updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Completed archive & P&L fields
    avg_rating = Column(Float, nullable=True)
    review_count = Column(Integer, nullable=False, default=0)
    highlighted_review = Column(Text, nullable=True)
    leader_rating = Column(Float, nullable=True)
    saarthi_rating = Column(Float, nullable=True)
    gross_revenue_inr = Column(Integer, nullable=False, default=0)
    vendor_cost_inr = Column(Integer, nullable=False, default=0)
    net_revenue_inr = Column(Integer, nullable=False, default=0)
    settlement_status = Column(String(40), nullable=False, default="pending")  # cleared | pending | in_audit

    legacy_trek_date = Column(Date, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=utcnow, nullable=False)

    trip = relationship("TripPackage", back_populates="batches")
    leader = relationship("TripLeader")
    saarthi = relationship("SaarthiGuide")
    transport_vendor = relationship("TransportVendor")
    hotel = relationship("HotelPartner")
    passengers = relationship("BatchPassenger", back_populates="batch", cascade="all, delete-orphan")
    attention_items = relationship("BatchAttentionItem", back_populates="batch", cascade="all, delete-orphan")
    field_updates = relationship(
        "BatchFieldUpdate",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="desc(BatchFieldUpdate.created_at)",
    )
    broadcasts = relationship("BatchBroadcast", back_populates="batch", cascade="all, delete-orphan")


class BatchPassenger(Base):
    __tablename__ = "batch_passengers"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("trip_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String(20), nullable=False)
    phone = Column(String(20), nullable=False)
    email = Column(String(255), nullable=True)
    seat_allocation = Column(String(80), nullable=True)
    pickup_location = Column(String(120), nullable=True)
    special_assistance = Column(String(255), nullable=True)
    biometric_status = Column(String(20), nullable=False, default="pending")  # cleared | pending
    payment_status = Column(String(30), nullable=False, default="paid")
    booking_ref = Column(String(80), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch = relationship("TripBatch", back_populates="passengers")


class BatchAttentionItem(Base):
    __tablename__ = "batch_attention_items"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("trip_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    severity = Column(String(20), nullable=False, default="warning")  # critical | warning
    issue_description = Column(Text, nullable=False)
    action_type = Column(String(40), nullable=False, default="view_checklist")
    action_label = Column(String(60), nullable=False, default="View Checklist")
    is_resolved = Column(Boolean, nullable=False, default=False, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch = relationship("TripBatch", back_populates="attention_items")


class BatchFieldUpdate(Base):
    __tablename__ = "batch_field_updates"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("trip_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    author_name = Column(String(120), nullable=False)
    author_role = Column(String(60), nullable=False, default="Trip Leader")
    update_type = Column(String(30), nullable=False, default="milestone")  # milestone | checkin | incident
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch = relationship("TripBatch", back_populates="field_updates")


class BatchBroadcast(Base):
    __tablename__ = "batch_broadcasts"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("trip_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    channel = Column(String(30), nullable=False, default="sms")  # sms | whatsapp | both
    title = Column(String(200), nullable=True)
    message = Column(Text, nullable=False)
    recipient_count = Column(Integer, nullable=False, default=0)
    sent_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    sent_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    batch = relationship("TripBatch", back_populates="broadcasts")


class ComplianceBanner(Base):
    __tablename__ = "compliance_banners"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    badge_text = Column(String(80), nullable=True)
    description = Column(Text, nullable=False)
    pending_count = Column(Integer, nullable=False, default=0)
    severity = Column(String(20), nullable=False, default="warning")
    action_url = Column(String(255), nullable=True)
    is_dismissed = Column(Boolean, nullable=False, default=False)
    dismissed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(Integer, primary_key=True, index=True)
    file_name = Column(String(255), nullable=False)
    original_name = Column(String(255), nullable=False)
    mime_type = Column(String(120), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    storage_provider = Column(String(30), nullable=False, default="local")
    storage_path = Column(String(500), nullable=False)
    url = Column(Text, nullable=False)
    folder = Column(String(80), nullable=False, default="trips")
    uploaded_by_id = Column(Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
