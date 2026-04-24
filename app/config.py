import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class BootstrapConfig:
    """Minimal config needed to stand up the DB before settings can be read from it."""
    database_url: str


def get_bootstrap_config() -> BootstrapConfig:
    return BootstrapConfig(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/forecasts.db"),
    )


def seed_settings_if_empty(session_factory) -> None:
    """Populate app_settings from config.json / env vars if the table is empty."""
    from app.database import AppSettings

    with session_factory() as session:
        if session.query(AppSettings).count() > 0:
            return

        lat = os.getenv("LOCATION_LAT")
        lon = os.getenv("LOCATION_LON")

        if not (lat and lon):
            config_path = Path(os.getenv("CONFIG_FILE", "config.json"))
            if not config_path.exists():
                raise ValueError(
                    "No location configured. Set LOCATION_LAT/LOCATION_LON env vars "
                    "or provide a config.json file."
                )
            with open(config_path) as f:
                data = json.load(f)
            lat = data["location"]["lat"]
            lon = data["location"]["lon"]

        interval = int(os.getenv("POLL_INTERVAL_MINUTES", "60"))

        session.add(
            AppSettings(
                id=1,
                lat=float(lat),
                lon=float(lon),
                poll_interval_minutes=interval,
                updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
        )
        session.commit()


def get_current_settings(session_factory):
    """Read the active settings row from the database."""
    from app.database import AppSettings

    with session_factory() as session:
        return session.query(AppSettings).one()
