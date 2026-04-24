from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MediaType(str, Enum):
    image = "image"
    video = "video"
    unknown = "unknown"


class PlanPipelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(..., min_length=1)
    media_type: MediaType = MediaType.unknown
    user_request: str = Field(..., min_length=1)
    constraints: dict[str, Any] = Field(default_factory=dict)
    available_tools: list[str] = Field(default_factory=list)
    tool_definitions: dict[str, Any] | list[dict[str, Any]] | None = None
    preferences: dict[str, Any] = Field(default_factory=dict)


class PipelineStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: int = Field(..., ge=1)
    tool: str = Field(..., min_length=1)
    model: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(..., min_length=1)


class PipelinePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: str = Field(..., min_length=1)
    primary_goal: str = Field(..., min_length=1)
    secondary_goals: list[str] = Field(default_factory=list)
    media_type: MediaType
    pipeline: list[PipelineStep] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_pipeline_not_empty(self) -> "PipelinePlan":
        if not self.pipeline:
            raise ValueError("pipeline must contain at least one step")
        return self


class ErrorInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    detail: str = ""


class PlanPipelineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    request_id: str
    plan_version: str = "v1"
    plan: PipelinePlan | None = None
    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def validate_result_shape(self) -> "PlanPipelineResponse":
        if self.ok and self.plan is None:
            raise ValueError("ok response must include plan")
        if self.ok and self.error is not None:
            raise ValueError("ok response must not include error")
        if not self.ok and self.error is None:
            raise ValueError("failed response must include error")
        if not self.ok and self.plan is not None:
            raise ValueError("failed response must not include plan")
        return self


class EngineNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: int = Field(..., ge=1)
    tool: str = Field(..., min_length=1)
    node_type: str = Field(..., min_length=1)
    node_config: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(..., min_length=1)


class PlanEngineNodesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    request_id: str
    plan_version: str = "v1"
    nodes: list[EngineNode] | None = None
    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def validate_result_shape(self) -> "PlanEngineNodesResponse":
        if self.ok and not self.nodes:
            raise ValueError("ok response must include non-empty nodes")
        if self.ok and self.error is not None:
            raise ValueError("ok response must not include error")
        if not self.ok and self.error is None:
            raise ValueError("failed response must include error")
        if not self.ok and self.nodes is not None:
            raise ValueError("failed response must not include nodes")
        return self


class HealthResponse(BaseModel):
    ok: bool
    service: str
    version: str

