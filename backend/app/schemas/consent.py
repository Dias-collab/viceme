from datetime import UTC, datetime

from pydantic import BaseModel


class Consent(BaseModel):
    user_id: str
    consent_type: str
    granted: bool
    timestamp: datetime = datetime.now(UTC)
