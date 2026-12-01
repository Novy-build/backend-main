"""Source export and real runtime-preview response contracts."""

from pydantic import BaseModel, ConfigDict, Field


class RuntimePreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appId: str


class RuntimePreviewResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    projectId: str = Field(min_length=1, max_length=200)


class RuntimePreviewResetResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clearedRecords: int
