from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.schemas import MediaType, PipelinePlan, PipelineStep, PlanPipelineRequest
from app.validators import PlannerError


GOAL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "super_resolution": ("超分", "分辨率", "放大", "两倍", "2倍", "二倍", "4倍", "四倍", "x2", "2x", "x4", "4x"),
    "denoise": ("去噪", "降噪", "噪声", "噪点", "noise", "denoise"),
    "deblock": ("去块", "块效应", "马赛克", "deblock"),
    "deblur": ("去模糊", "模糊", "deblur"),
    "sharpen": ("锐化", "细节", "清晰", "sharpen"),
    "color_enhance": ("色彩", "颜色", "饱和", "color"),
    "brightness_contrast": ("亮度", "对比度", "brightness", "contrast"),
    "enhance": ("增强", "提升画质", "变清晰", "更清晰", "修复", "enhance"),
}

GOAL_ORDER = [
    "denoise",
    "deblock",
    "deblur",
    "super_resolution",
    "enhance",
    "sharpen",
    "color_enhance",
    "brightness_contrast",
]

PRIMARY_GOAL_ORDER = [
    "super_resolution",
    "denoise",
    "deblock",
    "deblur",
    "enhance",
    "sharpen",
    "color_enhance",
    "brightness_contrast",
]

TOOL_CANDIDATES: dict[str, dict[str, tuple[str, ...]]] = {
    "super_resolution": {
        "video": (
            "video_super_resolution",
            "Node_FlashVSR",
            "NODE_FLASHVSR",
            "Node_VSR",
            "Node_PG",
            "Node_BSRGAN",
        ),
        "image": ("image_super_resolution", "Node_BSRGAN", "Node_PG"),
    },
    "denoise": {
        "video": ("video_denoise", "Node_Denoise"),
        "image": ("image_denoise", "Node_Denoise"),
    },
    "deblock": {
        "video": ("video_deblock", "Node_Deblocking"),
        "image": ("image_deblock", "Node_Deblocking"),
    },
    "deblur": {
        "video": ("video_deblur", "Node_RFNet"),
        "image": ("image_deblur", "Node_RFNet"),
    },
    "sharpen": {
        "video": ("video_sharpen", "sharpen", "Node_RF"),
        "image": ("image_sharpen", "sharpen", "Node_RF"),
    },
    "color_enhance": {
        "video": ("video_color_enhance", "color_enhance", "Node_Tonning"),
        "image": ("image_color_enhance", "color_enhance", "Node_Tonning"),
    },
    "brightness_contrast": {
        "video": ("video_brightness_contrast", "brightness_contrast", "Node_Tonning"),
        "image": ("image_brightness_contrast", "brightness_contrast", "Node_Tonning"),
    },
    "enhance": {
        "video": ("video_enhance", "video_sharpen", "sharpen", "Node_RF"),
        "image": ("image_enhance", "image_sharpen", "sharpen", "Node_RF"),
    },
}

REASONS = {
    "denoise": "先去除噪声，避免后续增强或超分阶段放大噪声",
    "deblock": "先降低块效应和压缩痕迹，提升后续处理的基础质量",
    "deblur": "先降低模糊感，为后续清晰度增强提供更稳定的输入",
    "super_resolution": "根据用户要求提升分辨率",
    "enhance": "对画面做整体增强，使视觉质量更接近用户期望",
    "sharpen": "增强边缘和细节，让画面更清晰",
    "color_enhance": "增强色彩表现，使画面观感更鲜明",
    "brightness_contrast": "调整亮度和对比度，改善整体可见性",
}


@dataclass(frozen=True)
class SelectedTool:
    goal: str
    tool: str


def build_rule_based_plan(payload: PlanPipelineRequest) -> PipelinePlan:
    media_type = _infer_media_type(payload)
    goals = _detect_goals(payload.user_request)
    if not goals:
        raise PlannerError(
            code="UNSUPPORTED_REQUEST",
            message="暂时无法识别用户需求",
            detail="第一阶段规则 planner 未识别到超分、去噪、增强、锐化、去模糊、色彩或亮度/对比度等目标",
        )

    selected = _select_tools(goals, media_type, payload.available_tools)
    primary_goal = _choose_primary_goal(goals)
    steps = [
        PipelineStep(
            step_id=index,
            tool=item.tool,
            model="",
            params=_build_params(item.goal, payload),
            reason=_build_reason(item.goal, payload),
        )
        for index, item in enumerate(selected, start=1)
    ]

    return PipelinePlan(
        task_type=f"{media_type.value}_enhancement",
        primary_goal=primary_goal,
        secondary_goals=[goal for goal in goals if goal != primary_goal],
        media_type=media_type,
        pipeline=steps,
    )


def _infer_media_type(payload: PlanPipelineRequest) -> MediaType:
    if payload.media_type != MediaType.unknown:
        return payload.media_type
    text = payload.user_request
    if any(word in text for word in ("视频", "影片", "video")):
        return MediaType.video
    if any(word in text for word in ("图片", "图像", "照片", "image", "photo")):
        return MediaType.image
    return MediaType.unknown


def _detect_goals(user_request: str) -> list[str]:
    text = user_request.lower()
    detected = [
        goal
        for goal, keywords in GOAL_KEYWORDS.items()
        if any(keyword in text for keyword in keywords)
    ]
    if "enhance" in detected and any(goal in detected for goal in ("super_resolution", "denoise", "sharpen")):
        detected.remove("enhance")
    return [goal for goal in PRIMARY_GOAL_ORDER if goal in detected]


def _select_tools(
    goals: list[str],
    media_type: MediaType,
    available_tools: list[str],
) -> list[SelectedTool]:
    if media_type == MediaType.unknown:
        raise PlannerError(
            code="UNKNOWN_MEDIA_TYPE",
            message="无法确定媒体类型",
            detail="请在 media_type 中指定 image 或 video，或在用户需求中明确图片/视频",
        )
    if not available_tools:
        raise PlannerError(
            code="NO_AVAILABLE_TOOL",
            message="当前没有可用工具",
            detail="available_tools 为空，无法生成处理流程",
        )

    available = {tool: tool for tool in available_tools}
    selected_by_goal: dict[str, SelectedTool] = {}
    for goal in goals:
        candidates = TOOL_CANDIDATES.get(goal, {}).get(media_type.value, ())
        tool = next((candidate for candidate in candidates if candidate in available), None)
        if tool is None:
            raise PlannerError(
                code="NO_AVAILABLE_TOOL",
                message="当前可用工具无法满足用户需求",
                detail=f"用户要求 {media_type.value} {goal}，但 available_tools 中缺少候选工具: {', '.join(candidates)}",
            )
        selected_by_goal[goal] = SelectedTool(goal=goal, tool=tool)

    return [
        selected_by_goal[goal]
        for goal in GOAL_ORDER
        if goal in selected_by_goal
    ]


def _choose_primary_goal(goals: list[str]) -> str:
    for goal in PRIMARY_GOAL_ORDER:
        if goal in goals:
            return goal
    return goals[0]


def _build_params(goal: str, payload: PlanPipelineRequest) -> dict[str, Any]:
    if goal != "super_resolution":
        return {}
    return {"scale": _detect_scale(payload)}


def _detect_scale(payload: PlanPipelineRequest) -> int | float:
    raw_scale = payload.constraints.get("scale")
    if isinstance(raw_scale, (int, float)) and raw_scale > 0:
        return raw_scale

    text = payload.user_request.lower()
    if any(word in text for word in ("四倍", "4倍", "x4", "4x")):
        return 4
    if any(word in text for word in ("两倍", "二倍", "2倍", "x2", "2x")):
        return 2
    return 2


def _build_reason(goal: str, payload: PlanPipelineRequest) -> str:
    if goal == "super_resolution":
        scale = _detect_scale(payload)
        media_label = ""
        if payload.media_type == MediaType.video:
            media_label = "视频"
        elif payload.media_type == MediaType.image:
            media_label = "图像"
        return f"根据用户要求进行 {scale} 倍{media_label}超分"
    return REASONS.get(goal, "根据用户需求选择该处理节点")
