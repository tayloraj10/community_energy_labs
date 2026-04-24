import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import sessionmaker

from app.database import ForecastRecord
from app.weather_client import WeatherClient

logger = logging.getLogger(__name__)


def poll_and_store(
    lat: float,
    lon: float,
    session_factory: sessionmaker,
    weather_client: WeatherClient,
) -> None:
    """Fetch current forecasts from NWS and persist them to the database."""
    try:
        forecasts = weather_client.fetch_hourly_forecasts(lat, lon)
    except Exception:
        logger.exception("Failed to fetch forecasts from NWS for (%.4f, %.4f)", lat, lon)
        return

    retrieved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    lat_stored = round(lat, 4)
    lon_stored = round(lon, 4)

    records = [
        ForecastRecord(
            retrieved_at=retrieved_at,
            lat=lat_stored,
            lon=lon_stored,
            forecast_time=fc.forecast_time,
            temperature=fc.temperature,
            temperature_unit=fc.temperature_unit,
        )
        for fc in forecasts
    ]

    with session_factory() as session:
        session.add_all(records)
        session.commit()

    logger.info(
        "Stored %d forecast records (retrieved_at=%s)", len(records), retrieved_at.isoformat()
    )


def create_scheduler(
    lat: float,
    lon: float,
    interval_minutes: int,
    session_factory: sessionmaker,
    weather_client: WeatherClient,
) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        poll_and_store,
        trigger="interval",
        minutes=interval_minutes,
        args=[lat, lon, session_factory, weather_client],
        id="nws_poll",
        # Run immediately on startup, then on the interval
        next_run_time=datetime.now(timezone.utc),
    )
    return scheduler
