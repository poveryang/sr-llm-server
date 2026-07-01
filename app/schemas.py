from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.feature_registry import CONTAINER_OPTIONS, DEFAULT_CONTAINER


class MediaType(str, Enum):
    image = "image"
    video = "video"
    unknown = "unknown"


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(..., min_length=1)
    media_type: MediaType = MediaType.unknown
    user_request: str = Field(..., min_length=1)
    constraints: dict[str, Any] = Field(default_factory=dict)
    available_tools: list[str] = Field(default_factory=list)
    preferences: dict[str, Any] = Field(default_factory=dict)


class OutputConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    container: Literal["MP4", "MXF OP1a", "TS", "FLV", "MOV"] = DEFAULT_CONTAINER


class AlgoConfigs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sr_preference: Literal["sr_frame", "sr_flashvsr"] | None = None
    SuperResolution: (
        Literal["sr576pT1080p", "sr1080pT2160p", "sr1080pT4320p", "customize"] | None
    ) = None
    target_width: int | None = None
    target_height: int | None = None
    SizeCompatible: Literal["add_black_border", "cropping", "stretching"] | None = None
    DeInterlace: Literal["disingle", "diYadif"] | None = None
    fps_double: bool | None = None
    denoise_lnhq_coef: Literal["low", "medium", "high"] | None = None
    dn_edvr: bool | None = None
    DeCompression: bool | None = None
    saturation_factor: int | None = None
    contrast_factor: int | None = None
    brightness_factor: int | None = None
    ColorGamut: Literal["cgSdr2Hdr", "cgHlgHdr2Sdr"] | None = None
    cgHdr_convert_curve: Literal["cgHdr_Hlg"] | None = None
    hdr_high: int | None = None
    terminal_max_light: int | None = None
    color_space: Literal["cgBT7092BT2020", "cgBT6012BT709"] | None = None
    frame_method: Literal["Copy", "Average", "LightFlow", "LightFlowNet"] | None = None
    Interpolate: Literal["ipX2", "ipX4"] | None = None


class PlanResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    algo_configs: AlgoConfigs
    output: OutputConfig = Field(default_factory=OutputConfig)


class ErrorInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    detail: str = ""


class PlanResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    request_id: str
    plan_version: str = "v1"
    message: str | None = None
    algo_configs: dict[str, Any] | None = None
    output: OutputConfig | None = None
    error: ErrorInfo | None = None

    @model_validator(mode="after")
    def validate_result_shape(self) -> "PlanResponse":
        if self.ok and self.algo_configs is None:
            raise ValueError("ok response must include algo_configs")
        if self.ok and self.output is None:
            raise ValueError("ok response must include output")
        if self.ok and not self.message:
            raise ValueError("ok response must include message")
        if self.ok and self.error is not None:
            raise ValueError("ok response must not include error")
        if not self.ok and self.error is None:
            raise ValueError("failed response must include error")
        if not self.ok and self.algo_configs is not None:
            raise ValueError("failed response must not include algo_configs")
        if not self.ok and self.output is not None:
            raise ValueError("failed response must not include output")
        return self


class HealthResponse(BaseModel):
    ok: bool
    service: str
    version: str
