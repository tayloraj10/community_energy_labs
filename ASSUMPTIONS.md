# Assumptions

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

9. **The application must remain running for polling to occur.** The scheduler
   runs in-process with the web server. If the container is stopped or crashes,
   no forecasts are collected during the downtime. There is no external job
   runner or cron trigger.

10. **Downtime creates gaps — there is no backfill.** If the application is
    offline for a period, forecasts that would have been retrieved during that
    window are permanently missed. The historical record will have gaps
    corresponding to any outage.

11. **NWS API failures are non-fatal and not retried immediately.** If a poll
    fails (network error, NWS outage, rate limit), the error is logged and the
    scheduler waits until the next scheduled interval to try again. No retry
    logic or dead-letter queue is implemented.
