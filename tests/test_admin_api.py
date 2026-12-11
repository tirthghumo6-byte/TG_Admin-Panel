import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Configure isolated SQLite test DB before importing app modules
TEST_DB_PATH = Path(__file__).resolve().parent / "test_admin.db"
TEST_UPLOAD_DIR = Path(__file__).resolve().parent / "test_uploads"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["LOCAL_UPLOAD_DIR"] = str(TEST_UPLOAD_DIR)
os.environ["MEDIA_STORAGE_PROVIDER"] = "local"
os.environ["DEFAULT_ADMIN_EMAIL"] = "vikram@tirthghumo.in"
os.environ["DEFAULT_ADMIN_PASSWORD"] = "Admin@123"
os.environ["DEFAULT_ADMIN_NAME"] = "Vikram Rathore"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.legacy import (  # noqa: E402
    UjjainOmkareshwarTraveller,
    UjjainOmkareshwarTrip,
    User,
)
from app.services.seed import seed_initial_data  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_initial_data(db, include_demo_trips=True)
        # Seed a legacy user and legacy Ujjain booking to verify cross-table manifest bridging
        user = User(
            full_name="Meera Joshi",
            email_address="meera.joshi@example.com",
            contact_number="9876543210",
            password_hash="hashed",
        )
        db.add(user)
        booking = UjjainOmkareshwarTrip(
            primary_email="meera.joshi@example.com",
            primary_traveller_name="Meera Joshi",
            primary_traveller_contact="9876543210",
            total_people=1,
            total_price=4999,
            meal_preference="Sattvik",
            trek_date=date.today() + timedelta(days=1),
            status="confirmed",
            payment_status="full",
            payment_screenshot="receipt.png",
            agree=True,
        )
        db.add(booking)
        db.flush()
        traveller = UjjainOmkareshwarTraveller(
            booking_id=booking.id,
            full_name="Meera Joshi",
            email_address="meera.joshi@example.com",
            age=42,
            gender="Female",
            pick_up_loc="Indore Junction",
            drop_loc="Indore Junction",
            contact_number="9876543210",
            whatsapp_number="9876543210",
            college_name="N/A",
            medical_details="None",
        )
        db.add(traveller)
        db.commit()

    with TestClient(app) as test_client:
        yield test_client

    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()
    if TEST_UPLOAD_DIR.exists():
        import shutil
        shutil.rmtree(TEST_UPLOAD_DIR, ignore_errors=True)


@pytest.fixture(scope="module")
def auth_headers(client):
    resp = client.post(
        "/api/admin/auth/login",
        json={"email": "vikram@tirthghumo.in", "password": "Admin@123"},
    )
    assert resp.status_code == 200
    token = resp.json()["accessToken"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_protection(client, auth_headers):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] is True

    unauth = client.get("/api/admin/dashboard/summary")
    assert unauth.status_code == 401

    me = client.get("/api/admin/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "vikram@tirthghumo.in"


def test_dashboard_endpoints(client, auth_headers):
    summary = client.get("/api/admin/dashboard/summary", headers=auth_headers)
    assert summary.status_code == 200
    data = summary.json()
    assert data["kpis"]["totalTrips"] >= 5
    assert data["operationalOverview"]["batchesWithoutLeader"] >= 1

    attention = client.get("/api/admin/dashboard/attention-trips?severity=all", headers=auth_headers)
    assert attention.status_code == 200
    assert attention.json()["counts"]["critical"] >= 1
    assert attention.json()["counts"]["warning"] >= 1

    dep = client.get("/api/admin/dashboard/upcoming-departures?days=14&page=1&limit=5", headers=auth_headers)
    assert dep.status_code == 200
    assert len(dep.json()["items"]) >= 1

    briefing = client.get("/api/admin/dashboard/daily-briefing/export", headers=auth_headers)
    assert briefing.status_code == 200
    assert "text/csv" in briefing.headers["content-type"]

    manifests = client.get("/api/admin/dashboard/daily-manifests/export", headers=auth_headers)
    assert manifests.status_code == 200
    assert "Meera Joshi" in manifests.text

    batch_res = client.post("/api/admin/dashboard/attention-trips/batch-resolve", headers=auth_headers)
    assert batch_res.status_code == 200
    assert batch_res.json()["resolvedCount"] >= 1


def test_all_trips_and_compliance_banners(client, auth_headers):
    res = client.get("/api/admin/trips?tripStatus=all&sortBy=departure_asc&page=1&limit=20", headers=auth_headers)
    assert res.status_code == 200
    body = res.json()
    assert body["summary"]["totalTrips"] >= 5
    assert len(body["items"]) >= 4

    csv_exp = client.get("/api/admin/trips/export?format=csv", headers=auth_headers)
    assert csv_exp.status_code == 200
    assert "Trip Code" in csv_exp.text

    xlsx_exp = client.get("/api/admin/trips/export?format=xlsx", headers=auth_headers)
    assert xlsx_exp.status_code == 200
    assert "spreadsheetml" in xlsx_exp.headers["content-type"]

    banners = client.get("/api/admin/compliance-banners", headers=auth_headers)
    assert banners.status_code == 200
    banner_id = banners.json()["items"][0]["id"]

    dismiss = client.patch(f"/api/admin/compliance-banners/{banner_id}/dismiss", headers=auth_headers)
    assert dismiss.status_code == 200
    assert dismiss.json()["isDismissed"] is True


def test_upcoming_manifest_bridge_and_broadcast(client, auth_headers):
    up = client.get("/api/admin/trips/upcoming?window=all", headers=auth_headers)
    assert up.status_code == 200
    items = up.json()["items"]
    assert len(items) >= 2

    ujjain_batch = next(i for i in items if "Ujjain" in i["title"])
    manifest = client.get(f"/api/admin/batches/{ujjain_batch['batchId']}/manifest", headers=auth_headers)
    assert manifest.status_code == 200
    names = [p["fullName"] for p in manifest.json()["passengers"]]
    assert "Meera Joshi" in names  # Bridged from legacy ujjain_omkareshwar_travellers!

    bc = client.post(
        f"/api/admin/batches/{ujjain_batch['batchId']}/broadcast",
        headers=auth_headers,
        json={"message": "Coach departs Indore Junction Gate 2 at 06:00 AM IST", "channel": "whatsapp"},
    )
    assert bc.status_code == 200
    assert bc.json()["recipientCount"] >= 1

    rosters = client.get("/api/admin/trips/upcoming/export-rosters", headers=auth_headers)
    assert rosters.status_code == 200
    assert "Batch Code" in rosters.text


def test_ongoing_and_completed_trips(client, auth_headers):
    ongoing = client.get("/api/admin/trips/ongoing", headers=auth_headers)
    assert ongoing.status_code == 200
    live_batch = ongoing.json()["items"][0]
    batch_id = live_batch["batchId"]

    gps = client.post("/api/admin/trips/ongoing/refresh-gps", headers=auth_headers)
    assert gps.status_code == 200
    assert gps.json()["updatedBatches"] >= 1

    fu = client.post(
        f"/api/admin/batches/{batch_id}/field-updates",
        headers=auth_headers,
        json={"message": "Reached Ayodhya border toll plaza safely", "updateType": "checkin", "paxAccounted": 30},
    )
    assert fu.status_code == 201

    sms = client.post(
        f"/api/admin/batches/{batch_id}/broadcast-sms",
        headers=auth_headers,
        json={"message": "Evening Saryu Aarti assembly at 06:15 PM"},
    )
    assert sms.status_code == 200

    completed = client.get("/api/admin/trips/completed?season=2026", headers=auth_headers)
    assert completed.status_code == 200
    comp_item = completed.json()["items"][0]

    pdf_resp = client.get(f"/api/admin/batches/{comp_item['batchId']}/pnl-report", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    dup_resp = client.post(f"/api/admin/trips/{comp_item['tripId']}/duplicate", headers=auth_headers)
    assert dup_resp.status_code == 201
    assert dup_resp.json()["status"] == "draft"
    assert "(Copy)" in dup_resp.json()["title"]


def test_create_trip_wizard_media_upload_and_publish(client, auth_headers):
    opts = client.get("/api/admin/trips/options", headers=auth_headers)
    assert opts.status_code == 200
    assert len(opts.json()["leaders"]) >= 1
    leader_id = opts.json()["leaders"][0]["id"]
    saarthi_id = opts.json()["saarthis"][0]["id"]

    # Step 1: Create draft
    created = client.post(
        "/api/admin/trips",
        headers=auth_headers,
        json={
            "title": "Dwarka & Somnath Sacred Jyotirlinga Yatra",
            "subtitle": "Coastal Gujarat Spiritual Circuit",
            "circuitRegion": "Temple Circuits",
            "durationDays": 4,
            "durationNights": 3,
            "exLocation": "Ex-Ahmedabad",
            "primarySacredNode": "Somnath & Dwarkadhish",
            "basePrice": 11999,
            "vipPrice": 15999,
        },
    )
    assert created.status_code == 201
    trip = created.json()
    trip_id = trip["id"]
    assert trip["tripCode"].startswith("#TG-")
    assert trip["status"] == "draft"

    # Attempt premature publish -> must fail 422 with missing requirements
    premature = client.post(f"/api/admin/trips/{trip_id}/publish", headers=auth_headers)
    assert premature.status_code == 422

    # Upload cover image via /media/upload
    upload = client.post(
        "/api/admin/media/upload",
        headers=auth_headers,
        files={"file": ("dwarka_cover.png", b"\x89PNG\r\n\x1a\nfake-png-bytes", "image/png")},
        data={"folder": "trips"},
    )
    assert upload.status_code == 200
    cover_url = upload.json()["url"]

    # Patch wizard steps 2..5
    patched = client.patch(
        f"/api/admin/trips/{trip_id}",
        headers=auth_headers,
        json={
            "inclusions": ["AC Coach", "Pure Veg Meals"],
            "itinerary": [
                {
                    "day": 1,
                    "title": "Day 1: Ahmedabad to Dwarka",
                    "slots": [{"time": "07:00 AM", "title": "Departure", "desc": "Morning prayers & coach boarding"}],
                }
            ],
            "coverImageUrl": cover_url,
            "coverImageName": "dwarka_cover.png",
            "faqs": [
                {
                    "category": "Darshan & Access",
                    "question": "Is mobile allowed inside Somnath sanctum?",
                    "answer": "Mobile phones must be deposited at the temple locker counter.",
                }
            ],
            "opsDefaults": {"leaderId": leader_id, "saarthiId": saarthi_id},
            "batches": [
                {
                    "startDate": (date.today() + timedelta(days=20)).isoformat(),
                    "endDate": (date.today() + timedelta(days=23)).isoformat(),
                    "totalSeats": 25,
                }
            ],
        },
    )
    assert patched.status_code == 200
    assert patched.json()["setupHealth"]["percent"] == 100

    # Publish trip
    published = client.post(f"/api/admin/trips/{trip_id}/publish", headers=auth_headers)
    assert published.status_code == 200
    assert published.json()["status"] == "published"
