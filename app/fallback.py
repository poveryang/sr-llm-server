from __future__ import annotations

from typing import Any

from app.feature_registry import resolve_available_features
from app.request_intent import (
    has_positive_super_resolution_intent,
    is_interpolation_only_request,
    is_super_resolution_excluded,
)
from app.schemas import MediaType, PlanRequest
from app.validators import PlannerError

FEATURE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "super_resolution": (
        "超分",
        "分辨率",
        "放大",
        "1080p",
        "4k",
        "8k",
        "2160",
        "4320",
        "清晰",
        "标清",
        "高清",
    ),
    "denoise": ("去噪", "降噪", "噪声", "噪点", "noise", "denoise"),
    "deinterlace": ("去交错", "交错", "deinterlace"),
    "decompression": ("去压缩", "伪影", "压缩伪影", "块效应", "decompression"),
    "color_adjustment": (
        "饱和",
        "对比度",
        "亮度",
        "色彩",
        "颜色",
        "color",
        "brightness",
        "contrast",
        "saturation",
    ),
    "hdr_conversion": ("hdr", "sdr转hdr", "hdr转sdr"),
    "color_space": ("色域", "bt.709", "bt709", "bt.2020", "bt2020", "bt.601", "bt601"),
    "frame_interpolation": ("补帧", "插帧", "帧率", "interpolat"),
}

CONTAINER_KEYWORDS: dict[str, tuple[str, ...]] = {
    "MOV": ("mov",),
    "TS": ("ts", "mpeg-ts"),
    "FLV": ("flv",),
    "MXF OP1a": ("mxf",),
}


def build_rule_based_plan(payload: PlanRequest) -> dict[str, Any]:
    media_type = _infer_media_type(payload)
    if media_type != MediaType.video:
        raise PlannerError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="当前服务仅支持视频处理",
            detail="请在 media_type 中指定 video",
        )

    available = resolve_available_features(payload.available_tools)
    detected = _detect_features(payload.user_request)
    selected = [feature for feature in detected if feature in available]
    if not selected:
        raise PlannerError(
            code="UNSUPPORTED_REQUEST",
            message="暂时无法识别用户需求",
            detail="规则 planner 未识别到可映射的功能",
        )

    algo_configs: dict[str, Any] = {}
    for feature in selected:
        algo_configs.update(_build_feature_params(feature, payload))

    if not algo_configs:
        raise PlannerError(
            code="EMPTY_PLAN",
            message="无法生成有效的处理配置",
            detail="规则 planner 未生成任何 algo_configs 参数",
        )

    return {
        "algo_configs": algo_configs,
        "output": {"container": _detect_container(payload.user_request)},
    }


def _infer_media_type(payload: PlanRequest) -> MediaType:
    if payload.media_type != MediaType.unknown:
        return payload.media_type
    text = payload.user_request.lower()
    if any(word in text for word in ("视频", "影片", "video")):
        return MediaType.video
    if any(word in text for word in ("图片", "图像", "照片", "image", "photo")):
        return MediaType.image
    return MediaType.unknown


def _detect_features(user_request: str) -> list[str]:
    text = user_request.lower()
    detected: list[str] = []
    for feature, keywords in FEATURE_KEYWORDS.items():
        if feature == "super_resolution":
            if has_positive_super_resolution_intent(text):
                detected.append(feature)
            continue
        if any(keyword in text for keyword in keywords):
            detected.append(feature)
    if (
        is_interpolation_only_request(user_request) or is_super_resolution_excluded(user_request)
    ) and "super_resolution" in detected:
        detected.remove("super_resolution")
    order = list(FEATURE_KEYWORDS.keys())
    return [feature for feature in order if feature in detected]


def _build_feature_params(feature: str, payload: PlanRequest) -> dict[str, Any]:
    if feature == "super_resolution":
        return _build_super_resolution(payload)
    if feature == "denoise":
        return _build_denoise(payload)
    if feature == "deinterlace":
        return _build_deinterlace(payload)
    if feature == "decompression":
        return {"DeCompression": True}
    if feature == "color_adjustment":
        return _build_color_adjustment(payload)
    if feature == "hdr_conversion":
        return _build_hdr(payload)
    if feature == "color_space":
        return _build_color_space(payload)
    if feature == "frame_interpolation":
        return _build_frame_interpolation(payload)
    return {}


def _build_super_resolution(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    width, height = _frame_size(payload)

    if any(word in text for word in ("标清", "576", "480", "修复")) or (
        width is not None and height is not None and width <= 720 and height <= 576
    ):
        return {
            "sr_preference": "sr_flashvsr",
            "SuperResolution": "sr576pT1080p",
        }
    if any(word in text for word in ("8k", "4320", "四倍", "4倍", "x4", "4x")):
        return {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT4320p",
        }
    if any(word in text for word in ("4k", "2160", "uhd")):
        return {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT2160p",
        }
    if any(word in text for word in ("自定义", "customize")) or (
        payload.constraints.get("target_width") and payload.constraints.get("target_height")
    ):
        target_width = int(payload.constraints.get("target_width", 3840))
        target_height = int(payload.constraints.get("target_height", 2160))
        return {
            "sr_preference": "sr_frame",
            "SuperResolution": "customize",
            "target_width": target_width + (target_width % 2),
            "target_height": target_height + (target_height % 2),
            "SizeCompatible": "add_black_border",
        }
    return {
        "sr_preference": "sr_frame",
        "SuperResolution": "sr1080pT2160p",
    }


def _build_denoise(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    if any(word in text for word in ("高", "strong", "high")):
        strength = "high"
    elif any(word in text for word in ("低", "light", "low")):
        strength = "low"
    else:
        strength = "medium"

    result = {"denoise_lnhq_coef": strength}
    if _can_use_dn_edvr(payload):
        result["dn_edvr"] = any(word in text for word in ("增强", "edvr", "强力"))
    return result


def _build_deinterlace(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    method = "diYadif" if "yadif" in text else "disingle"
    result: dict[str, Any] = {"DeInterlace": method}
    if method == "disingle" and any(word in text for word in ("倍帧", "双倍帧率", "fps_double", "60fps")):
        result["fps_double"] = True
    return result


def _build_color_adjustment(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    result: dict[str, Any] = {}
    if any(word in text for word in ("饱和", "saturation")):
        result["saturation_factor"] = 15
    if any(word in text for word in ("对比度", "contrast")):
        result["contrast_factor"] = 10
    if any(word in text for word in ("亮度", "brightness", "增亮", "变亮")):
        result["brightness_factor"] = 10
    if not result:
        result = {
            "saturation_factor": 10,
            "contrast_factor": 5,
            "brightness_factor": 5,
        }
    return result


def _build_hdr(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    if any(word in text for word in ("hdr转sdr", "hlg", "转sdr", "hdr2sdr")):
        return {"ColorGamut": "cgHlgHdr2Sdr"}
    return {
        "ColorGamut": "cgSdr2Hdr",
        "cgHdr_convert_curve": "cgHdr_Hlg",
        "hdr_high": 260,
        "terminal_max_light": 1000,
    }


def _build_color_space(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    if any(word in text for word in ("bt.601", "bt601", "601")):
        return {"color_space": "cgBT6012BT709"}
    return {"color_space": "cgBT7092BT2020"}


def _build_frame_interpolation(payload: PlanRequest) -> dict[str, Any]:
    text = payload.user_request.lower()
    if any(word in text for word in ("光流", "lightflownet")):
        method = "LightFlowNet"
        interpolate = "ipX2"
    elif any(word in text for word in ("光流", "lightflow")):
        method = "LightFlow"
        interpolate = "ipX2"
    elif "average" in text or "平均" in text:
        method = "Average"
        interpolate = "ipX4" if any(word in text for word in ("4倍", "x4", "4x")) else "ipX2"
    else:
        method = "Copy"
        interpolate = "ipX4" if any(word in text for word in ("4倍", "x4", "4x")) else "ipX2"
    return {"frame_method": method, "Interpolate": interpolate}


def _detect_container(user_request: str) -> str:
    text = user_request.lower()
    for container, keywords in CONTAINER_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            return container
    return "MP4"


def _frame_size(payload: PlanRequest) -> tuple[int | None, int | None]:
    width = payload.constraints.get("frame_width")
    height = payload.constraints.get("frame_height")
    if isinstance(width, (int, float)) and isinstance(height, (int, float)):
        return int(width), int(height)
    return None, None


def _can_use_dn_edvr(payload: PlanRequest) -> bool:
    width, height = _frame_size(payload)
    if width is None or height is None:
        return False
    return width <= 720 and height <= 576
