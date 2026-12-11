from logging.config import fileConfig
from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.database import Base
from app.models import admin as _admin_models  # noqa: F401
from app.models import legacy as _legacy_models  # noqa: F401

config = context.config
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.normalized_database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

ADMIN_TABLES = {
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


def include_object(object_, name, type_, reflected, compare_to):
    # Restrict Alembic autogenerate to admin tables so legacy app tables remain untouched
    if type_ == "table":
        return name in ADMIN_TABLES
    return True


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
