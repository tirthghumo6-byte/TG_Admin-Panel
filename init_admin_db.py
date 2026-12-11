
from app.core.database import Base, engine, SessionLocal
from app.core.config import get_settings
import app.models  # Register both admin and legacy models

from app.services.seed import seed_initial_data


ADMIN_TABLE_NAMES = [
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
]


def initialize_admin_database():
    settings = get_settings()

    if not settings.DEFAULT_ADMIN_EMAIL or not settings.DEFAULT_ADMIN_PASSWORD:
        raise RuntimeError(
            "DEFAULT_ADMIN_EMAIL and DEFAULT_ADMIN_PASSWORD must be configured."
        )

    # Select ONLY admin tables.
    # Existing legacy tables will not be created or modified.
    admin_tables = [
        Base.metadata.tables[name]
        for name in ADMIN_TABLE_NAMES
    ]

    print("Creating missing admin tables...")

    Base.metadata.create_all(
        bind=engine,
        tables=admin_tables,
        checkfirst=True,
    )

    print("Admin tables created/verified.")

    # Create initial admin account only.
    # Do not insert demo trips, fake passengers, or sample data.
    with SessionLocal() as db:
        seed_initial_data(db, include_demo_trips=False)

    print("Initial admin account seeded successfully.")


if __name__ == "__main__":
    initialize_admin_database()
