from __future__ import annotations

from pydantic import BaseModel, Field


class SendEmailResult(BaseModel):
    id: str
    from_address: str
    to: list[str] = Field(default_factory=list)
    subject: str
    summary: str
