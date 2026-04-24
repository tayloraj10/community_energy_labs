# Weather Forecast Tracker

Tracks how hourly temperature forecasts for a given location change over time,
using the [weather.gov API](https://www.weather.gov/documentation/services-web-api).
Every poll interval the app fetches the next 72 hours of hourly forecasts and
stores them. A query endpoint lets you look up the highest and lowest forecast
ever recorded for a specific date and UTC hour.

---

## Requirements

- Docker and Docker Compose (v2+)

---

## Configuration

The tracked location is set via `config.json` (included in the repo):

```json
{
  "location": {
    "lat": "39.7456",
    "lon": "-97.0892"
  }
}
```

You can also override via environment variables without editing the file:

| Variable               | Default                              | Description                          |
|------------------------|--------------------------------------|--------------------------------------|
| `LOCATION_LAT`         | *(from config.json)*                 | Latitude to track                    |
| `LOCATION_LON`         | *(from config.json)*                 | Longitude to track                   |
| `POLL_INTERVAL_MINUTES`| `60`                                 | How often to poll the NWS API        |
| `DATABASE_URL`         | `sqlite:////app/data/forecasts.db`   | SQLAlchemy database URL              |

---

## Building and Running

### With Docker Compose (recommended)

```bash
# Build and start
docker compose up --build

# Run in background
docker compose up --build -d

# Stop
docker compose down
```

Forecast data is persisted in a Docker named volume (`forecast-data`) so it
survives container restarts.

### With Docker directly

```bash
# Build
docker build -t weather-tracker .

# Run (data lost on container removal — mount a host dir to persist)
docker run -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  -e LOCATION_LAT=39.7456 \
  -e LOCATION_LON=-97.0892 \
  weather-tracker
```

---

## API

Once running, the service is available at `http://localhost:8000`.

### `GET /health`

Returns `{"status": "ok"}`. Useful for readiness checks.

### `GET /forecast/extremes`

Returns the highest and lowest temperature forecast ever stored for the given
location, date, and UTC hour.

**Query parameters:**

| Parameter | Type   | Description                        |
|-----------|--------|------------------------------------|
| `lat`     | float  | Latitude                           |
| `lon`     | float  | Longitude                          |
| `date`    | string | Date in `YYYY-MM-DD` format        |
| `hour`    | int    | UTC hour of day (0–23)             |

**Example:**

```
GET /forecast/extremes?lat=39.7456&lon=-97.0892&date=2024-01-20&hour=15
```

**Response:**

```json
{
  "lat": 39.7456,
  "lon": -97.0892,
  "date": "2024-01-20",
  "hour_utc": 15,
  "highest_forecast_f": 38.0,
  "lowest_forecast_f": 34.0,
  "sample_count": 4
}
```

`sample_count` indicates how many distinct retrieval snapshots contributed to
the result. Variance between `highest_forecast_f` and `lowest_forecast_f`
reflects how much the NWS forecast changed between polls.

### Interactive docs

FastAPI auto-generates docs at `http://localhost:8000/docs`.

---

## Assumptions

1. **US locations only.** The weather.gov API only covers the United States.
   Supplying a non-US coordinate will return an error from the NWS `/points`
   endpoint, which the app logs and retries on the next poll.

2. **Temperatures are stored in Fahrenheit.** The NWS API returns °F for US
   locations by default. The value is stored as returned; no unit conversion
   is performed.

3. **All timestamps are UTC.** Forecast times from the NWS response include a
   local-time offset. The app converts them to naive UTC before storage so
   queries using UTC hours are unambiguous.

4. **Coordinates are matched to 4 decimal places (~11 m precision).** Lat/lon
   values stored and queried are rounded to 4 decimal places. A small epsilon
   (0.0001°) is used in SQL comparisons to absorb floating-point storage noise.

5. **SQLite is the local datastore.** No external database service is required.
   The file is written to `/app/data/forecasts.db` inside the container, backed
   by a named Docker volume.

6. **A single location is polled per instance.** The scheduler tracks one
   lat/lon pair set at startup. Running multiple instances with different
   config files or env vars is the intended way to track multiple locations;
   they can share the same SQLite file safely via the query endpoint.

7. **The first poll runs immediately on startup.** Rather than waiting a full
   interval before any data is collected, the scheduler fires once as soon as
   the app starts, then repeats on the configured interval.

8. **"Next 72 hours" is relative to retrieval time.** Any hourly period whose
   start time falls within 72 hours of when the API was called is stored.
   Periods beyond that cutoff are discarded.
