# Data Retention Policy

## MVP Policy

ViceMe alpha uses local storage for demonstration and development. There is no automatic cloud retention.

| Data type | Storage | MVP retention |
| --- | --- | --- |
| Profiles | SQLite | Until local DB is deleted |
| Life schedules | SQLite | Until local DB is deleted |
| Goals and plans | SQLite | Until local DB is deleted |
| Progress logs | SQLite | Until local DB is deleted |
| Behavior memories | SQLite + Chroma | Until local DB/Chroma is deleted |
| Agent traces | SQLite | Until local DB is deleted |
| Run metrics | SQLite | Until local DB is deleted |
| Google Calendar token | JSON file | Until token file is deleted |

## Recommended Production Policy

- Keep raw traces for 30 days by default.
- Keep aggregate run metrics for 180 days.
- Allow users to delete profile, goals, memory, and calendar tokens from the UI.
- Encrypt tokens and secrets at rest.
- Separate operational metrics from personal content.
- Avoid sending PII to remote LLM providers unless the user explicitly opts in.

## Manual Deletion for Demo

```powershell
Remove-Item backend/viceme.db -ErrorAction SilentlyContinue
Remove-Item data/chroma -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item data/google_calendar_token.json -ErrorAction SilentlyContinue
```
