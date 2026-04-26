import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func

from app.config import get_bootstrap_config, get_current_settings, seed_settings_if_empty
from app.database import AppSettings, ForecastRecord, get_engine, get_session_factory, init_db
from app.scheduler import create_scheduler, poll_and_store
from app.weather_client import WeatherClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

bootstrap = get_bootstrap_config()
engine = get_engine(bootstrap.database_url)
init_db(engine)

SessionLocal = get_session_factory(engine)
seed_settings_if_empty(SessionLocal)

weather_client = WeatherClient()
_initial_settings = get_current_settings(SessionLocal)
scheduler = create_scheduler(
    _initial_settings.poll_interval_minutes,
    SessionLocal,
    weather_client,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    s = get_current_settings(SessionLocal)
    logger.info(
        "Scheduler started — polling (%.4f, %.4f) every %d min",
        s.lat, s.lon, s.poll_interval_minutes,
    )
    yield
    scheduler.shutdown(wait=False)
    weather_client.close()


app = FastAPI(title="Weather Forecast Tracker", version="1.0.0", lifespan=lifespan)


class SettingsUpdate(BaseModel):
    lat: float
    lon: float
    poll_interval_minutes: int = Field(default=60, ge=1)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/settings")
def read_settings():
    s = get_current_settings(SessionLocal)
    return {
        "lat": s.lat,
        "lon": s.lon,
        "poll_interval_minutes": s.poll_interval_minutes,
        "updated_at": s.updated_at.isoformat() + "Z",
    }


@app.put("/settings")
def update_settings(body: SettingsUpdate):
    with SessionLocal() as session:
        s = session.query(AppSettings).one()
        interval_changed = s.poll_interval_minutes != body.poll_interval_minutes
        s.lat = body.lat
        s.lon = body.lon
        s.poll_interval_minutes = body.poll_interval_minutes
        s.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        session.commit()

    if interval_changed:
        scheduler.reschedule_job("nws_poll", trigger="interval", minutes=body.poll_interval_minutes)
        logger.info("Poll interval updated to %d min", body.poll_interval_minutes)

    logger.info("Settings updated: lat=%.4f lon=%.4f interval=%d", body.lat, body.lon, body.poll_interval_minutes)
    return {"status": "updated", "lat": body.lat, "lon": body.lon, "poll_interval_minutes": body.poll_interval_minutes}


@app.get("/forecast/records")
def get_all_records(
    limit: int = Query(default=100, ge=1, le=1000, description="Max records to return"),
    offset: int = Query(default=0, ge=0, description="Number of records to skip"),
):
    with SessionLocal() as session:
        total = session.query(func.count(ForecastRecord.id)).scalar()
        rows = (
            session.query(ForecastRecord)
            .order_by(ForecastRecord.retrieved_at.desc(), ForecastRecord.forecast_time)
            .offset(offset)
            .limit(limit)
            .all()
        )

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "records": [
            {
                "id": r.id,
                "retrieved_at": r.retrieved_at.isoformat() + "Z",
                "lat": r.lat,
                "lon": r.lon,
                "forecast_time": r.forecast_time.isoformat() + "Z",
                "temperature": r.temperature,
                "temperature_unit": r.temperature_unit,
            }
            for r in rows
        ],
    }


@app.get("/forecast/extremes")
def get_forecast_extremes(
    lat: float = Query(..., description="Latitude of the location, to 4 decimal places (e.g. 39.7456)"),
    lon: float = Query(..., description="Longitude of the location, to 4 decimal places (e.g. -97.0892)"),
    date: date = Query(..., description="Date to query (YYYY-MM-DD)"),
    hour: int = Query(..., ge=0, le=23, description="UTC hour of day (0-23)"),
):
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
