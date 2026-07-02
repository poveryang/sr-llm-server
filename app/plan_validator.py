from __future__ import annotations

from typing import Any

from app.feature_registry import (
    CONTAINER_OPTIONS,
    DEFAULT_CONTAINER,
    FEATURE_PARAM_KEYS,
    PARAM_TO_FEATURE,
    PLATFORM_FORBIDDEN_KEYS,
    resolve_available_features,
)
from app.request_intent import (
    is_interpolation_only_request,
    is_super_resolution_excluded,
)
from app.schemas import AlgoConfigs, OutputConfig, PlanRequest, PlanResult
from app.validators import PlannerError

_HDR_HIGH_OPTIONS = {200, 220, 240, 260, 300, 350, 400}
_TERMINAL_MAX_LIGHT_OPTIONS = {300, 350, 400, 450, 500, 600, 700, 800, 900, 1000}


def validate_and_sanitize_plan(raw: dict[str, Any], request: PlanRequest) -> PlanResult:
    if not isinstance(raw, dict):
        raise PlannerError(
            code="PLAN_SCHEMA_INVALID",
            message="LLM 规划结果结构无效",
            detail="顶层必须是 JSON 对象",
        )

    algo_raw = raw.get("algo_configs", {})
    output_raw = raw.get("output", {})
    if not isinstance(algo_raw, dict):
        raise PlannerError(
            code="PLAN_SCHEMA_INVALID",
            message="LLM 规划结果结构无效",
            detail="algo_configs 必须是对象",
        )
    if output_raw is not None and not isinstance(output_raw, dict):
        raise PlannerError(
            code="PLAN_SCHEMA_INVALID",
            message="LLM 规划结果结构无效",
            detail="output 必须是对象",
        )

    sanitized = _sanitize_algo_configs(algo_raw, request)
    output = _sanitize_output(output_raw or {})
    if not sanitized:
        raise PlannerError(
            code="EMPTY_PLAN",
            message="无法生成有效的处理配置",
            detail="用户需求未映射到任何可用功能参数",
        )

    try:
        algo_configs = AlgoConfigs.model_validate(sanitized)
    except Exception as exc:
        raise PlannerError(
            code="PLAN_SCHEMA_INVALID",
            message="algo_configs 字段值无效",
            detail=str(exc),
        ) from exc

    return PlanResult(algo_configs=algo_configs, output=output)


def plan_result_to_response_dict(result: PlanResult) -> dict[str, Any]:
    algo = result.algo_configs.model_dump(exclude_none=True)
    return {
        "algo_configs": algo,
        "output": result.output.model_dump(),
    }


def _sanitize_algo_configs(algo_raw: dict[str, Any], request: PlanRequest) -> dict[str, Any]:
    available = resolve_available_features(request.available_tools)
    cleaned: dict[str, Any] = {}

    for key, value in algo_raw.items():
        if key in PLATFORM_FORBIDDEN_KEYS:
            continue
        if key not in PARAM_TO_FEATURE:
            continue
        feature = PARAM_TO_FEATURE[key]
        if feature not in available:
            continue
        cleaned[key] = value

    cleaned = _complete_partial_features(cleaned)
    cleaned = _apply_dependency_rules(cleaned, request)
    if is_interpolation_only_request(request.user_request) or is_super_resolution_excluded(
        request.user_request
    ):
        for key in FEATURE_PARAM_KEYS["super_resolution"]:
            cleaned.pop(key, None)
    cleaned = {key: value for key, value in cleaned.items() if value is not None}
    return cleaned


def _complete_partial_features(algo: dict[str, Any]) -> dict[str, Any]:
    result = dict(algo)
    sr_keys = FEATURE_PARAM_KEYS["super_resolution"]
    if any(key in result for key in sr_keys):
        result.setdefault("sr_preference", "sr_frame")
        result.setdefault("SuperResolution", "sr1080pT2160p")

    deinterlace_keys = FEATURE_PARAM_KEYS["deinterlace"]
    if any(key in result for key in deinterlace_keys):
        result.setdefault("DeInterlace", "disingle")

    denoise_keys = FEATURE_PARAM_KEYS["denoise"]
    if any(key in result for key in denoise_keys):
        result.setdefault("denoise_lnhq_coef", "medium")

    frame_keys = FEATURE_PARAM_KEYS["frame_interpolation"]
    if any(key in result for key in frame_keys):
        result.setdefault("frame_method", "LightFlow")
        result.setdefault("Interpolate", "ipX2")

    return result


def _sanitize_output(output_raw: dict[str, Any]) -> OutputConfig:
    container = output_raw.get("container") if output_raw else None
    if container is None or container == "":
        container = DEFAULT_CONTAINER
    if container not in CONTAINER_OPTIONS:
        raise PlannerError(
            code="INVALID_OUTPUT",
            message="导出容器格式无效",
            detail=f"container={container} 不在允许值 {list(CONTAINER_OPTIONS)} 中",
        )
    return OutputConfig(container=container)


def _apply_dependency_rules(algo: dict[str, Any], request: PlanRequest) -> dict[str, Any]:
    result = dict(algo)

    sr = result.get("SuperResolution")
    if sr == "customize":
        result = _ensure_customize_resolution(result)
    elif sr in {"sr1080pT2160p", "sr1080pT4320p"}:
        result.pop("SizeCompatible", None)
        result.pop("target_width", None)
        result.pop("target_height", None)
    elif sr is not None:
        result.pop("target_width", None)
        result.pop("target_height", None)

    if result.get("DeInterlace") != "disingle":
        result.pop("fps_double", None)

    if not _can_use_dn_edvr(request):
        result.pop("dn_edvr", None)
    elif result.get("dn_edvr") is False:
        result.pop("dn_edvr", None)

    if result.get("ColorGamut") == "cgSdr2Hdr":
        result.setdefault("cgHdr_convert_curve", "cgHdr_Hlg")
        result.setdefault("hdr_high", 260)
        result.setdefault("terminal_max_light", 1000)
        if result.get("hdr_high") not in _HDR_HIGH_OPTIONS:
            result["hdr_high"] = 260
        if result.get("terminal_max_light") not in _TERMINAL_MAX_LIGHT_OPTIONS:
            result["terminal_max_light"] = 1000
        result.pop("contrast_factor", None)
    elif result.get("ColorGamut") == "cgHlgHdr2Sdr":
        for key in ("cgHdr_convert_curve", "hdr_high", "terminal_max_light"):
            result.pop(key, None)
    elif "ColorGamut" not in result:
        for key in ("cgHdr_convert_curve", "hdr_high", "terminal_max_light"):
            result.pop(key, None)

    if result.get("ColorGamut"):
        result.pop("contrast_factor", None)

    frame_method = result.get("frame_method")
    if result.get("Interpolate") == "ipX4" and frame_method not in {"Copy", "Average"}:
        result["Interpolate"] = "ipX2"

    result = _clamp_numeric_fields(result)
    return _drop_orphan_fields(result)


def _ensure_customize_resolution(algo: dict[str, Any]) -> dict[str, Any]:
    width = algo.get("target_width")
    height = algo.get("target_height")
    if width is None or height is None:
        raise PlannerError(
            code="INVALID_PLAN",
            message="自定义超分缺少目标分辨率",
            detail="SuperResolution=customize 时必须提供偶数 target_width 和 target_height",
        )
    if not isinstance(width, int) or not isinstance(height, int):
        raise PlannerError(
            code="INVALID_PLAN",
            message="自定义超分分辨率无效",
            detail="target_width 和 target_height 必须是整数",
        )
    if width % 2 != 0 or height % 2 != 0:
        width = width + (width % 2)
        height = height + (height % 2)
        algo["target_width"] = width
        algo["target_height"] = height
    if not (146 <= width <= 7680):
        raise PlannerError(
            code="INVALID_PLAN",
            message="target_width 超出允许范围",
            detail="允许范围 146-7680（偶数）",
        )
    if not (50 <= height <= 4320):
        raise PlannerError(
            code="INVALID_PLAN",
            message="target_height 超出允许范围",
            detail="允许范围 50-4320（偶数）",
        )
    algo.setdefault("SizeCompatible", "add_black_border")
    return algo


def _can_use_dn_edvr(request: PlanRequest) -> bool:
    width = request.constraints.get("frame_width")
    height = request.constraints.get("frame_height")
    if not isinstance(width, (int, float)) or not isinstance(height, (int, float)):
        return False
    return int(width) <= 720 and int(height) <= 576


def _clamp_numeric_fields(algo: dict[str, Any]) -> dict[str, Any]:
    for key in ("saturation_factor", "brightness_factor"):
        if key in algo and isinstance(algo[key], (int, float)):
            algo[key] = max(-100, min(100, int(algo[key])))
    if "contrast_factor" in algo and isinstance(algo["contrast_factor"], (int, float)):
        algo["contrast_factor"] = max(0, min(100, int(algo["contrast_factor"])))
    return algo


def _drop_orphan_fields(algo: dict[str, Any]) -> dict[str, Any]:
    active_features = {
        feature
        for feature, keys in FEATURE_PARAM_KEYS.items()
        if any(key in algo for key in keys)
    }
    cleaned = dict(algo)
    for key in list(cleaned):
        feature = PARAM_TO_FEATURE.get(key)
        if feature and feature not in active_features:
            cleaned.pop(key, None)

    if "super_resolution" not in active_features:
        for key in FEATURE_PARAM_KEYS["super_resolution"]:
            cleaned.pop(key, None)
    if "deinterlace" not in active_features:
        for key in FEATURE_PARAM_KEYS["deinterlace"]:
            cleaned.pop(key, None)
    if "denoise" not in active_features:
        for key in FEATURE_PARAM_KEYS["denoise"]:
            cleaned.pop(key, None)
    if "decompression" not in active_features:
        cleaned.pop("DeCompression", None)
    if "color_adjustment" not in active_features:
        for key in FEATURE_PARAM_KEYS["color_adjustment"]:
            cleaned.pop(key, None)
    if "hdr_conversion" not in active_features:
        for key in FEATURE_PARAM_KEYS["hdr_conversion"]:
            cleaned.pop(key, None)
    if "color_space" not in active_features:
        cleaned.pop("color_space", None)
    if "frame_interpolation" not in active_features:
        for key in FEATURE_PARAM_KEYS["frame_interpolation"]:
            cleaned.pop(key, None)

    return cleaned
