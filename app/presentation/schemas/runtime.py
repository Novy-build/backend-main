"""Public generated-application runtime HTTP schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from app.domain.entities.app_data import DataValue
from app.presentation.schemas.app_data import RecordResponse


class ExecuteActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    executionId: str = Field(min_length=1, max_length=200)
    inputs: dict[str, JsonValue] = Field(default_factory=dict, max_length=100)

    @model_validator(mode="after")
    def validate_runtime_values(self) -> ExecuteActionRequest:
        _validate_runtime_value(self.inputs, depth=0)
        return self


class ExecuteActionResponse(BaseModel):
    branch: Literal["success"] = "success"
    output: dict[str, Any]


class RuntimeRecordListResponse(BaseModel):
    records: list[RecordResponse]


class RuntimeCodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=320)


class RuntimeCodeVerifyRequest(RuntimeCodeRequest):
    code: str = Field(pattern=r"^\d{6}$")


class RuntimeUserResponse(BaseModel):
    id: str
    email: str
    isAnonymous: bool = False


class RuntimeAuthResponse(BaseModel):
    user: RuntimeUserResponse
    csrfToken: str


class VisionChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    actionId: str = Field(min_length=1, max_length=200)
    inputs: dict[str, DataValue] = Field(default_factory=dict, max_length=100)


class VisionChallengeResponse(BaseModel):
    challengeId: str
    expiresAt: str


def _validate_runtime_value(value: JsonValue, *, depth: int) -> None:
    if depth > 8:
        raise ValueError("Runtime action values may contain at most 8 nested levels.")
    if isinstance(value, str):
        if len(value) > 100_000:
            raise ValueError("Runtime action text values are too large.")
        return
    if isinstance(value, list):
        if len(value) > 2_000:
            raise ValueError("Runtime action arrays may contain at most 2,000 items.")
        for item in value:
            _validate_runtime_value(item, depth=depth + 1)
        return
    if isinstance(value, dict):
        if len(value) > 200:
            raise ValueError("Runtime action objects may contain at most 200 keys.")
        for key, item in value.items():
            if len(key) > 200:
                raise ValueError("Runtime action object keys are too long.")
            _validate_runtime_value(item, depth=depth + 1)
