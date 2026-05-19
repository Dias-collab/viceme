# Privacy and Consent

## MVP Data Scope

ViceMe is a local-first capstone prototype. The MVP stores user data locally in SQLite and Chroma collections unless the user explicitly connects an external provider such as Google Calendar or a remote LLM API.

Stored data may include:

- profile fields: display name, age, city, timezone, occupation, work status, preferences, constraints;
- life schedule blocks and capacity metrics;
- goals, generated plans, warnings, and schedule proposals;
- daily check-ins, progress logs, behavior memories, and memory graph edges;
- agent traces, LLM trace metadata, run metrics, and user response feedback;
- OAuth token files only when the user connects Google Calendar.

## Consent Model

The Streamlit prototype uses explicit user actions:

- Save profile;
- Generate schedule;
- Generate plan;
- Submit daily check-in;
- Connect Google Calendar;
- Save response feedback.

Agents do not directly change fixed user commitments. They create `ScheduleChangeProposal` objects. The Governance Agent validates each proposal and either applies low-risk changes, asks for confirmation, or rejects invalid/high-risk changes.

## PII Protection

The backend includes basic PII redaction for:

- email addresses;
- phone-number-like strings;
- Telegram/WhatsApp/social handles;
- simple address-like strings.

This is an MVP regex-based anonymization layer, not a production-grade DLP system. Before production, ViceMe should add stronger entity detection, encrypted secrets, deletion workflows, and audit controls.

## External Providers

Local Ollama is preferred for low-cost private inference. If OpenAI, DeepSeek, Claude, Gemini, Google Calendar, or web search are enabled, data may be sent to those providers according to their respective terms.

## User Controls

For the capstone MVP, data deletion is manual:

- delete `backend/viceme.db`;
- delete `data/chroma/`;
- delete `data/google_calendar_token.json`;
- clear `.env` secrets.

Production should expose UI controls for export, deletion, consent revocation, and token disconnect.
