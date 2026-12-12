# Runtime Operations

## Current local mode
- One process hosts the central Bot Builder bot.
- The coordinator manages one polling loop per registered bot token; the Rubika API scopes getUpdates to a single token, so one API request cannot fetch updates for every independent bot.
- A shared semaphore limits concurrent network requests.
- Each bot has its own persisted offset and adaptive polling state.
- Messages for one bot are processed in order; different bots may run concurrently within a configured cap.
- Do not run two active pollers for the same token at the same time.

## Adaptive polling
- The minimum idle interval is 1 second by default; after empty or duplicate-only responses it grows by a factor of 1.7, capped at 3 seconds.
- When a fresh update is processed, the next getUpdates request starts immediately so queued updates are drained without an added sleep.
- Each bot adapts independently. One active bot does not force idle bots to poll rapidly.
- Network or handler failures use a separate exponential retry backoff, capped at 60 seconds; recovery resets idle polling to its minimum.
- These are local client-side intervals. Do not send an undocumented long-poll timeout parameter unless Rubika's API contract is verified.

## Reliability
- Separate network receiving from block execution.
- A failing bot execution must not stop other bots.
- Bound queue size, task count, execution duration, message length and graph steps.
- On shutdown, stop polling, finish or safely abandon in-flight work, and close database connections.
- Track health state without recording tokens or message contents unnecessarily.

## Deployment transition
- Local mode uses polling and a local SQLite database.
- Server mode may use Webhooks after a public HTTPS endpoint is configured.
- A future multi-process server deployment will require a database/server queue strategy and distributed per-bot locks; SQLite/local queues are not the final scale-out design.
