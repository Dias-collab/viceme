# Compliance and Ethics

## Transparency

ViceMe exposes:

- agent traces;
- LLM provider/model;
- prompt and response previews with PII masking;
- RAG sources;
- fallback warnings;
- proposal governance decisions;
- run metrics and user response feedback.

## Consent

The MVP records consent for:

- local profile/schedule/goal storage;
- calendar free/busy access;
- daily check-ins used to improve future plans.

## Bias Assessment

The MVP includes a basic bias-risk check for discriminatory recommendation markers involving age or gender. Recommendations should remain task- and capacity-based, not identity-based.

## Human Oversight

Agents do not directly rewrite fixed user commitments. They create `ScheduleChangeProposal` objects. The Governance Agent validates proposals and chooses:

- `applied` for low-risk valid proposals;
- `asked_user` for medium/high-risk proposals;
- `rejected` for invalid proposals.

## Known Limits

The MVP is not a regulated medical, legal, or financial product. Production deployment would require stronger policy review, security review, accessibility testing, and jurisdiction-specific compliance checks.
