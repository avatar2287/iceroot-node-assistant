# Architecture

The bot has four boundaries:

1. Telegram receives commands and delivers alerts.
2. `IceRootAPI` makes read-only requests to the official public testnet proxy.
3. One monitor loop polls shared network data and fans changes out to subscribers.
4. SQLite stores minimal preferences and previous public state for change detection.

No endpoint accepts user-provided URLs. Validator input is used only as a name or `tice1`
address inside a fixed JSON request to the configured API origin. This prevents the bot from
being used as an SSRF proxy.

SQLite WAL is sufficient for a small community deployment. A future high-availability public
service should use PostgreSQL, Redis-based rate limits and webhook mode, but that complexity
is intentionally outside this self-hosted MVP.

