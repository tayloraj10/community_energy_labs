import logging
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import httpx

logger = logging.getLogger(__name__)

NWS_BASE = "https://api.weather.gov"
# NWS requires a descriptive User-Agent per their API policy
REQUEST_HEADERS = {
    "User-Agent": "(weather-forecast-tracker/1.0, tayloraj10@gmail.com)",
    "Accept": "application/geo+json",
}
FORECAST_WINDOW_HOURS = 72


class HourlyForecast(NamedTuple):
    forecast_time: datetime  # naive UTC
    temperature: float
    temperature_unit: str


class WeatherClient:
    def __init__(self):
        self._http = httpx.Client(headers=REQUEST_HEADERS, timeout=30.0)
        # Cache the forecast URL per location — it rarely changes
        self._forecast_url_cache: dict[str, str] = {}

    def _get_hourly_forecast_url(self, lat: float, lon: float) -> str:
        key = f"{lat:.4f},{lon:.4f}"
        if key not in self._forecast_url_cache:
            resp = self._http.get(f"{NWS_BASE}/points/{lat:.4f},{lon:.4f}")
            resp.raise_for_status()
            self._forecast_url_cache[key] = resp.json()["properties"]["forecastHourly"]
            logger.debug("Resolved hourly forecast URL for %s", key)
        return self._forecast_url_cache[key]

    def fetch_hourly_forecasts(self, lat: float, lon: float) -> list[HourlyForecast]:
        """
        Returns hourly forecasts for the next 72 hours from the NWS API.
        All times are converted to naive UTC before being returned.
        """
        url = self._get_hourly_forecast_url(lat, lon)
        resp = self._http.get(url)
        resp.raise_for_status()

        periods = resp.json()["properties"]["periods"]
        cutoff = datetime.now(timezone.utc) + timedelta(hours=FORECAST_WINDOW_HOURS)

        results: list[HourlyForecast] = []
        for period in periods:
            # startTime includes a UTC offset, e.g. "2024-01-15T14:00:00-06:00"
            start = datetime.fromisoformat(period["startTime"])
            start_utc = start.astimezone(timezone.utc).replace(
                minute=0, second=0, microsecond=0, tzinfo=None
            )

            if start_utc > cutoff.replace(tzinfo=None):
                break

            results.append(
                HourlyForecast(
                    forecast_time=start_utc,
                    temperature=float(period["temperature"]),
                    temperature_unit=period["temperatureUnit"],
                )
            )

        logger.info("Fetched %d hourly periods for (%.4f, %.4f)", len(results), lat, lon)
        return results

    def close(self):
        self._http.close()
