from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

Stem = Literal["vocals", "instrumental", "drums", "bass"]


class SeparationRequest(BaseModel):
    separation_id: UUID
    audio_url: HttpUrl = Field(description="The MP3 from download-service.")
    stems: list[Stem] = Field(min_length=1)
    title: str | None = Field(
        None,
        description=(
            "The YouTube title, used as the job name in VOISEN. Without "
            "it, the job is named after separation_id."
        ),
    )


class VoisenStem(BaseModel):
    key: str | None = Field(None, description="Musical key, e.g. `C major`.")


class VoisenJobResult(BaseModel):
    """VOISEN's webhook body. Fields the service doesn't use are left
    out."""

    job_id: str
    status: Literal["completed", "failed"]
    error: str | None = None
    bpm: float | None = None
    stems: dict[str, VoisenStem] | None = None
