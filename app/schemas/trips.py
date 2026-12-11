from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SetupHealthItem(BaseModel):
    key: str
    label: str
    status: str  # DONE | PENDING


class SetupHealth(BaseModel):
    percent: int
    items: List[SetupHealthItem]


class ItinerarySlotIn(BaseModel):
    time: str = ""
    title: str
    desc: str = ""


class ItineraryDayIn(BaseModel):
    day: int = Field(ge=1)
    title: str
    slots: List[ItinerarySlotIn] = Field(default_factory=list)


class FaqItemIn(BaseModel):
    category: str = "Darshan & Access"
    question: str
    answer: str
    sortOrder: int = 0


class MediaItemIn(BaseModel):
    url: str
    fileName: str
    caption: Optional[str] = None
    sizeBytes: Optional[int] = None
    mimeType: Optional[str] = None


class BatchScheduleIn(BaseModel):
    id: Optional[int] = None
    batchCode: Optional[str] = None
    startDate: date
    endDate: date
    seasonLabel: Optional[str] = None
    batchType: str = "Fixed Departure"
    boardingPoint: Optional[str] = None
    boardingTime: Optional[str] = None
    totalSeats: int = Field(default=24, ge=1)
    minPax: int = Field(default=10, ge=1)
    basePriceOverride: Optional[int] = None
    vipPriceOverride: Optional[int] = None
    lifecycleStatus: str = "upcoming"
    bookingStatus: str = "open"
    leaderId: Optional[int] = None
    saarthiId: Optional[int] = None
    transportVendorId: Optional[int] = None
    hotelId: Optional[int] = None
    legacyTrekDate: Optional[date] = None


class OpsDefaultsIn(BaseModel):
    leaderId: Optional[int] = None
    saarthiId: Optional[int] = None
    transportVendorId: Optional[int] = None
    hotelId: Optional[int] = None
    boardingPoint: Optional[str] = None
    boardingTime: Optional[str] = None


class TripCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    subtitle: Optional[str] = None
    circuitRegion: str = "Central India"
    category: Optional[str] = None
    durationDays: int = Field(default=2, ge=1)
    durationNights: int = Field(default=1, ge=0)
    exLocation: Optional[str] = None
    primarySacredNode: Optional[str] = None
    routeTitle: Optional[str] = None
    routePath: Optional[str] = None
    routeMeta: Optional[str] = None
    basePrice: int = Field(default=0, ge=0)
    vipPrice: Optional[int] = Field(default=None, ge=0)
    bookingSourceKey: Optional[str] = None


class TripUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=220)
    subtitle: Optional[str] = None
    circuitRegion: Optional[str] = None
    category: Optional[str] = None
    durationDays: Optional[int] = Field(default=None, ge=1)
    durationNights: Optional[int] = Field(default=None, ge=0)
    exLocation: Optional[str] = None
    primarySacredNode: Optional[str] = None
    routeTitle: Optional[str] = None
    routePath: Optional[str] = None
    routeMeta: Optional[str] = None
    basePrice: Optional[int] = Field(default=None, ge=0)
    vipPrice: Optional[int] = Field(default=None, ge=0)
    inclusions: Optional[List[str]] = None
    exclusions: Optional[List[str]] = None
    mealPlan: Optional[str] = None
    itinerary: Optional[List[ItineraryDayIn]] = None
    coverImageUrl: Optional[str] = None
    coverImageName: Optional[str] = None
    gallery: Optional[List[MediaItemIn]] = None
    videos: Optional[List[MediaItemIn]] = None
    faqs: Optional[List[FaqItemIn]] = None
    batches: Optional[List[BatchScheduleIn]] = None
    opsDefaults: Optional[OpsDefaultsIn] = None
    bookingSourceKey: Optional[str] = None


class TripDetailOut(BaseModel):
    id: int
    tripCode: str
    avatarCode: str
    title: str
    subtitle: Optional[str]
    circuitRegion: str
    category: str
    durationDays: int
    durationNights: int
    exLocation: Optional[str]
    primarySacredNode: Optional[str]
    routeTitle: Optional[str]
    routePath: Optional[str]
    routeMeta: Optional[str]
    basePrice: int
    vipPrice: Optional[int]
    status: str
    inclusions: List[str]
    exclusions: List[str]
    mealPlan: Optional[str]
    coverImageUrl: Optional[str]
    coverImageName: Optional[str]
    gallery: List[Dict[str, Any]]
    videos: List[Dict[str, Any]]
    itinerary: List[Dict[str, Any]]
    faqs: List[Dict[str, Any]]
    batches: List[Dict[str, Any]]
    opsDefaults: Dict[str, Any]
    bookingSourceKey: Optional[str]
    setupHealth: SetupHealth
    publishedAt: Optional[datetime]
    createdAt: datetime
    updatedAt: datetime


class BatchResolveRequest(BaseModel):
    ids: Optional[List[int]] = None


class BroadcastRequest(BaseModel):
    message: str = Field(min_length=3, max_length=1500)
    channel: str = "sms"
    title: Optional[str] = None


class FieldUpdateRequest(BaseModel):
    message: str = Field(min_length=2, max_length=1500)
    updateType: str = "checkin"  # milestone | checkin | incident
    authorName: Optional[str] = None
    currentLocation: Optional[str] = None
    nextDestination: Optional[str] = None
    nextEta: Optional[str] = None
    weatherCondition: Optional[str] = None
    paxAccounted: Optional[int] = Field(default=None, ge=0)
    vitalsSummary: Optional[str] = None


class AssignCrewRequest(BaseModel):
    leaderId: Optional[int] = None
    saarthiId: Optional[int] = None


class UpdateTransportRequest(BaseModel):
    transportVendorId: Optional[int] = None
    vehicleLabel: Optional[str] = None
    driverName: Optional[str] = None
    driverPhone: Optional[str] = None
    transportVerified: bool = True
