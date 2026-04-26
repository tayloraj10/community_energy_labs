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

These values are used to seed the `app_settings` database table on first
startup. After that, use `PUT /settings` to change them without restarting.

You can also override the seed values via environment variables:

| Variable               | Default                              | Description                                        |
|------------------------|--------------------------------------|----------------------------------------------------|
| `LOCATION_LAT`         | *(from config.json)*                 | Latitude to track (seed only)                      |
| `LOCATION_LON`         | *(from config.json)*                 | Longitude to track (seed only)                     |
| `POLL_INTERVAL_MINUTES`| `60`                                 | How often to poll the NWS API (seed only)          |
| `DATABASE_URL`         | `sqlite:////app/data/forecasts.db`   | SQLAlchemy database URL                            |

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

Forecast data is persisted in `./data/forecasts.db` via a bind mount so it
survives container restarts and is accessible on the host.

### With Docker directly

```bash
# Build
docker build -t weather-tracker .

# Run
docker run -p 8000:8000 \
  -v $(pwd)/data:/app/data \
  -e LOCATION_LAT=39.7456 \
  -e LOCATION_LON=-97.0892 \
  weather-tracker
```

---

## API

Once running, the service is available at `http://localhost:8000`.

Interactive docs are available at `http://localhost:8000/docs`.

---

### `GET /health`

Returns `{"status": "ok"}`. Useful for readiness checks.

---

### `GET /settings`

Returns the current tracked location and poll interval.

**Response:**
```json
{
  "lat": 39.7456,
  "lon": -97.0892,
  "poll_interval_minutes": 60,
  "updated_at": "2024-01-20T12:00:00Z"
}
```

---

### `PUT /settings`

Updates the tracked location and/or poll interval. Takes effect immediately
without a restart — if the interval changes, the scheduler is rescheduled live.

**Request body:**
```json
{
  "lat": 40.7128,
  "lon": -74.0060,
  "poll_interval_minutes": 30
}
```

---

### `GET /forecast/records`

Returns all raw forecast records stored in the database, ordered by most recent
retrieval first.

**Query parameters:**

| Parameter | Type | Default | Description                        |
|-----------|------|---------|------------------------------------|
| `limit`   | int  | `100`   | Max records to return (max 1000)   |
| `offset`  | int  | `0`     | Number of records to skip          |

**Response:**
```json
{
  "total": 288,
  "offset": 0,
  "limit": 100,
  "records": [
    {
      "id": 1,
      "retrieved_at": "2024-01-20T12:00:00Z",
      "lat": 39.7456,
      "lon": -97.0892,
      "forecast_time": "2024-01-20T15:00:00Z",
      "temperature": 38.0,
      "temperature_unit": "F"
    }
  ]
}
```

---

### `GET /forecast/extremes`

Returns the highest and lowest temperature forecast ever stored for the given
location, date, and UTC hour across all retrieval snapshots.

**Query parameters:**

| Parameter | Type   | Description                                        |
|-----------|--------|----------------------------------------------------|
| `lat`     | float  | Latitude to 4 decimal places (e.g. `39.7456`)      |
| `lon`     | float  | Longitude to 4 decimal places (e.g. `-97.0892`)    |
| `date`    | string | Date in `YYYY-MM-DD` format                        |
| `hour`    | int    | UTC hour of day (0–23)                             |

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

---

## Assumptions

See [ASSUMPTIONS.md](ASSUMPTIONS.md).
