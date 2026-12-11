"""Create missing tables in Supabase/PostgreSQL (checkfirst=True) and seed initial admin data."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.database import Base, SessionLocal, engine
from app.models import admin as admin_models  # noqa: F401
from app.models import legacy as _legacy_models  # noqa: F401
from app.services.seed import seed_initial_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize admin tables and seed data.")
    parser.add_argument(
        "--admin-only",
        action="store_true",
        help="Only create the default admin user without seeding demo trips/batches.",
    )
    args = parser.parse_args()

    print("Creating missing admin tables (checkfirst=True)...")
    admin_tables = [
        table
        for table in Base.metadata.sorted_tables
        if table.name
        in {
            "admin_users",
            "trip_leaders",
            "saarthi_guides",
            "transport_vendors",
            "hotel_partners",
            "trip_packages",
            "trip_itinerary_days",
            "trip_faqs",
            "trip_batches",
            "batch_passengers",
            "batch_attention_items",
            "batch_field_updates",
            "batch_broadcasts",
            "compliance_banners",
            "media_assets",
        }
    ]
    Base.metadata.create_all(bind=engine, tables=admin_tables, checkfirst=True)
    with SessionLocal() as db:
        seed_initial_data(db, include_demo_trips=not args.admin_only)
    print("Database initialization and seeding completed.")


if __name__ == "__main__":
    main()
