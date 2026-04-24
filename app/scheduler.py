import logging
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import sessionmaker

from app.database import ForecastRecord
from app.weather_client import WeatherClient

logger = logging.getLogger(__name__)


def poll_and_store(session_factory: sessionmaker, weather_client: WeatherClient) -> None:
    """Read current settings from DB, fetch forecasts from NWS, and persist them."""
    from app.config import get_current_settings

    settings = get_current_settings(session_factory)
    lat, lon = settings.lat, settings.lon

    try:
        forecasts = weather_client.fetch_hourly_forecasts(lat, lon)
    except Exception:
        logger.exception("Failed to fetch forecasts from NWS for (%.4f, %.4f)", lat, lon)
        return

    retrieved_at = datetime.now(timezone.utc).replace(tzinfo=None)

    records = [
        ForecastRecord(
            retrieved_at=retrieved_at,
            lat=round(lat, 4),
            lon=round(lon, 4),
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
        "Stored %d forecast records for (%.4f, %.4f) at %s",
        len(records),
        lat,
        lon,
        retrieved_at.isoformat(),
    )


def create_scheduler(
    interval_minutes: int,
    session_factory: sessionmaker,
    weather_client: WeatherClient,
) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        poll_and_store,
        trigger="interval",
        minutes=interval_minutes,
        args=[session_factory, weather_client],
        id="nws_poll",
        next_run_time=datetime.now(timezone.utc),
    )
    return scheduler
