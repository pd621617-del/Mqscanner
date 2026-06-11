# MQ-Scanner
High-performance stock screening pipeline for Minervini, Qullamaggie, and Surf strategies.

## Core Components
- Cache-first architecture using SQLite (`cache/market_data.db`).
- Multi-strategy scanning (SEPA, QULL Breakout/EP/Parabolic, EMA9/21 Surf).
- Integrated MCP handler for Hermes Agent.
- Phased-runner workflow for disciplined development.

## Project Structure
- `/scanners`: Strategy implementations.
- `/src`: MCP handler and core services.
- `/cache`: Market data persistence.
- `/output`: Scan results and history.
- `/phases`: Development logs and reports.
