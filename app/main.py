import logging
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Query
from sqlalchemy import func

from app.config import load_config
from app.database import ForecastRecord, get_engine, get_session_factory, init_db
from app.scheduler import create_scheduler, poll_and_store
from app.weather_client import WeatherClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

config = load_config()
engine = get_engine(config.database_url)
init_db(engine)

SessionLocal = get_session_factory(engine)
weather_client = WeatherClient()
scheduler = create_scheduler(
    config.location.lat,
    config.location.lon,
    config.poll_interval_minutes,
    SessionLocal,
    weather_client,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    logger.info(
        "Scheduler started — polling (%.4f, %.4f) every %d min",
        config.location.lat,
        config.location.lon,
        config.poll_interval_minutes,
    )
    yield
    scheduler.shutdown(wait=False)
    weather_client.close()


app = FastAPI(title="Weather Forecast Tracker", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/forecast/extremes")
def get_forecast_extremes(
    lat: float = Query(..., description="Latitude of the location"),
    lon: float = Query(..., description="Longitude of the location"),
    date: date = Query(..., description="Date to query (YYYY-MM-DD)"),
    hour: int = Query(..., ge=0, le=23, description="UTC hour of day (0-23)"),
):
    """
    Returns the highest and lowest temperature forecast ever recorded in the
    database for the given location, date, and UTC hour across all retrieval
    snapshots stored so far.
    """
    lat_r = round(lat, 4)
    lon_r = round(lon, 4)

    with SessionLocal() as session:
        row = (
            session.query(
                func.max(ForecastRecord.temperature).label("max_temp"),
                func.min(ForecastRecord.temperature).label("min_temp"),
                func.count(ForecastRecord.id).label("sample_count"),
            )
            .filter(
                # Use a small epsilon instead of exact equality to handle float storage
                func.abs(ForecastRecord.lat - lat_r) < 0.0001,
                func.abs(ForecastRecord.lon - lon_r) < 0.0001,
                func.date(ForecastRecord.forecast_time) == date.isoformat(),
                func.strftime("%H", ForecastRecord.forecast_time) == f"{hour:02d}",
            )
            .one()
        )

    if row.sample_count == 0:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No forecast data found for ({lat}, {lon}) "
                f"on {date} at {hour:02d}:00 UTC. "
                "The poller may not have run yet, or this location/time is outside "
                "the stored 72-hour window."
            ),
        )

    return {
        "lat": lat,
        "lon": lon,
        "date": date.isoformat(),
        "hour_utc": hour,
        "highest_forecast_f": row.max_temp,
        "lowest_forecast_f": row.min_temp,
        "sample_count": row.sample_count,
    }
