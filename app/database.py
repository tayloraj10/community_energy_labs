from pathlib import Path

from sqlalchemy import Column, DateTime, Float, Integer, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


class AppSettings(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, default=1)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    poll_interval_minutes = Column(Integer, nullable=False, default=60)
    updated_at = Column(DateTime, nullable=False)


class ForecastRecord(Base):
    __tablename__ = "forecast_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # When this snapshot was pulled from the API (naive UTC)
    retrieved_at = Column(DateTime, nullable=False)
    # Location stored rounded to 4 decimal places (~11m precision)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    # The specific hour this temperature forecast is for (naive UTC)
    forecast_time = Column(DateTime, nullable=False, index=True)
    temperature = Column(Float, nullable=False)
    temperature_unit = Column(String(1), nullable=False, default="F")


def get_engine(database_url: str):
    # Ensure the data directory exists before SQLite tries to create the file
    if database_url.startswith("sqlite:///"):
        db_path = Path(database_url.replace("sqlite:///", "", 1))
        db_path.parent.mkdir(parents=True, exist_ok=True)

    return create_engine(
        database_url,
        connect_args={"check_same_thread": False},
    )


def init_db(engine):
    Base.metadata.create_all(engine)


def get_session_factory(engine):
    return sessionmaker(bind=engine)
