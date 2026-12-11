# TirthGhumo Admin Panel Backend (FastAPI + SQLAlchemy + Supabase PostgreSQL)

Backend REST API for the 6 trip-management pages of the TirthGhumo Admin Panel, designed to run alongside your existing Supabase PostgreSQL tables without modifying them.

## Tech Stack
- **Framework**: FastAPI + Uvicorn
- **ORM & Migrations**: SQLAlchemy 2.0 + Alembic + `psycopg2-binary`
- **Database**: PostgreSQL (Supabase)
- **Auth**: JWT Bearer Authentication (`PyJWT` + `bcrypt`)
- **Exports**: CSV, XLSX (`openpyxl`), and P&L Audit PDF (`fpdf2`)
- **Media Storage**: Local disk (`uploads/`) or Supabase Storage bucket

## Quick Start

1. **Configure Environment**
   Copy `.env.example` to `.env` and fill in your Supabase `DATABASE_URL`:
   ```env
   DATABASE_URL=postgresql+psycopg2://postgres.[ref]:[password]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require
   ```

2. **Initialize Tables & Seed Default Admin**
   ```powershell
   .\.venv\Scripts\python.exe scripts\init_db.py
   ```
   Use `--admin-only` if you only want the default admin user (`vikram@tirthghumo.in` / `Admin@123`) without demo trips/batches.

3. **Run the API Server**
   ```powershell
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
   Interactive API Docs: `http://localhost:8000/docs`

## Legacy Table Integration
All existing models from your pilgrim app (`ujjain_omkareshwar_trip`, `chota_pachmarhi`, `pachmarhi`, `heritage_trip`, `odt_bookings1`, `manali_trip_booking`, `tamia`, `rishikesh_haridwar`, `users`, `notifications`, `saarthi_form`, etc.) are mapped in `app/models/legacy.py`.
- Linking a `TripPackage.booking_source_key` (e.g. `ujjain_omkareshwar`) automatically merges confirmed travellers from the legacy tables into `GET /api/admin/batches/{batchId}/manifest`.
- Broadcasting departure/SMS alerts creates records in `batch_broadcasts` and delivers in-app `notifications` to matching registered `users`.

## Implemented API Endpoints
- **Auth**: `POST /api/admin/auth/login`, `GET /api/admin/auth/me`, `POST /api/admin/auth/users`
- **Dashboard**: `GET /api/admin/dashboard/summary`, `GET /api/admin/dashboard/attention-trips`, `POST /api/admin/dashboard/attention-trips/batch-resolve`, `PATCH /api/admin/dashboard/attention-trips/{id}/resolve`, `GET /api/admin/dashboard/upcoming-departures`, `GET /api/admin/dashboard/daily-briefing/export`, `GET /api/admin/dashboard/daily-manifests/export`
- **All Trips**: `GET /api/admin/trips`, `GET /api/admin/trips/export`, `GET /api/admin/compliance-banners`, `PATCH /api/admin/compliance-banners/{id}/dismiss`
- **Upcoming**: `GET /api/admin/trips/upcoming`, `GET /api/admin/batches/{id}/manifest`, `POST /api/admin/batches/{id}/broadcast`, `GET /api/admin/trips/upcoming/export-rosters`
- **Ongoing**: `GET /api/admin/trips/ongoing`, `POST /api/admin/trips/ongoing/refresh-gps`, `POST /api/admin/batches/{id}/field-updates`, `POST /api/admin/batches/{id}/broadcast-sms`
- **Completed**: `GET /api/admin/trips/completed`, `GET /api/admin/batches/{id}/pnl-report`, `GET /api/admin/trips/completed/export`, `POST /api/admin/trips/{id}/duplicate`
- **Create / Edit Wizard**: `GET /api/admin/trips/options`, `POST /api/admin/trips`, `GET /api/admin/trips/{id}`, `PATCH /api/admin/trips/{id}`, `POST /api/admin/media/upload`, `POST /api/admin/trips/{id}/publish`
- **Batch Triage Actions**: `PATCH /api/admin/batches/{id}/assign-crew`, `PATCH /api/admin/batches/{id}/transport`, `PATCH /api/admin/batches/{id}/verify-manifest`
