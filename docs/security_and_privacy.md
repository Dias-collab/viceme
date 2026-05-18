# Security and Privacy

## Implemented MVP Controls

- Input validation through Pydantic schemas.
- Basic content filtering for unsafe goals and prompt injection attempts.
- PII redaction for email, phone-number-like strings, handles, and simple address-like text.
- PII masking before LLM prompt/response previews are stored in traces.
- FastAPI in-memory rate limiting globally and separately for `/plans/generate`.
- Streamlit login/register for local demo identity.
- Consent records in SQLite for local storage, calendar free/busy access, and check-in based memory.

## Domain Boundary

ViceMe is a planning assistant. It does not diagnose health conditions, provide medical treatment, replace a lawyer, replace a financial advisor, or provide emergency support.

## Known Limitations

- Rate limiting is in-memory. Production should use Redis or API gateway limits.
- Streamlit auth is demo-grade. Production needs session hardening, token-based API auth, and CSRF protections.
- Regex PII detection is not a full DLP system.
- OAuth tokens should be encrypted at rest in production.

## Data Controls

The MVP includes UI controls for:

- exporting user data;
- deleting personal memory;
- clearing traces;
- disconnecting Google Calendar.
