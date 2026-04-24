import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class LocationConfig:
    lat: float
    lon: float


@dataclass
class AppConfig:
    location: LocationConfig
    poll_interval_minutes: int
    database_url: str


def load_config() -> AppConfig:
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

    return AppConfig(
        location=LocationConfig(lat=float(lat), lon=float(lon)),
        poll_interval_minutes=int(os.getenv("POLL_INTERVAL_MINUTES", "60")),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/forecasts.db"),
    )
