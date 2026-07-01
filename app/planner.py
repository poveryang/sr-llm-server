from __future__ import annotations

import logging

from app.config import get_settings
from app.fallback import build_rule_based_plan
from app.json_repair import parse_llm_plan_json
from app.llm_client import LLMClient, LLMClientError
from app.message_builder import build_plan_message
from app.plan_validator import plan_result_to_response_dict, validate_and_sanitize_plan
from app.prompt_builder import build_planning_prompt
from app.schemas import ErrorInfo, MediaType, PlanRequest, PlanResponse, PlanResult
from app.validators import PlannerError

logger = logging.getLogger(__name__)


class PipelinePlanner:
    """Planner with LLM-first and rule-based fallback strategy."""

    async def plan(self, payload: PlanRequest) -> PlanResponse:
        settings = get_settings()
        try:
            result = await self._build_plan(payload)
            response_data = plan_result_to_response_dict(result)
            return PlanResponse(
                ok=True,
                request_id=payload.request_id,
                plan_version=settings.plan_version,
                message=build_plan_message(response_data["algo_configs"], response_data["output"]),
                algo_configs=response_data["algo_configs"],
                output=result.output,
                error=None,
            )
        except PlannerError as exc:
            logger.info(
                "planner_rejected request_id=%s code=%s detail=%s",
                payload.request_id,
                exc.code,
                exc.detail,
            )
            return PlanResponse(
                ok=False,
                request_id=payload.request_id,
                plan_version=settings.plan_version,
                algo_configs=None,
                output=None,
                error=ErrorInfo(code=exc.code, message=exc.message, detail=exc.detail),
            )
        except Exception as exc:
            logger.exception("planner_failed request_id=%s", payload.request_id)
            return PlanResponse(
                ok=False,
                request_id=payload.request_id,
                plan_version=settings.plan_version,
                algo_configs=None,
                output=None,
                error=ErrorInfo(
                    code="INTERNAL_ERROR",
                    message="服务内部错误",
                    detail=str(exc),
                ),
            )

    async def _build_plan(self, payload: PlanRequest) -> PlanResult:
        _reject_non_video_request(payload)
        try:
            return await self._build_plan_with_llm(payload)
        except (PlannerError, LLMClientError) as exc:
            logger.info(
                "llm_planning_failed request_id=%s code=%s detail=%s fallback=rule_based",
                payload.request_id,
                getattr(exc, "code", "UNKNOWN"),
                str(getattr(exc, "detail", str(exc))),
            )

        raw = build_rule_based_plan(payload)
        return validate_and_sanitize_plan(raw, payload)

    async def _build_plan_with_llm(self, payload: PlanRequest) -> PlanResult:
        settings = get_settings()
        llm_client = LLMClient(settings)
        system_prompt, user_prompt = build_planning_prompt(payload)
        raw_output = await llm_client.complete_json(system_prompt, user_prompt)
        parsed = parse_llm_plan_json(raw_output)
        return validate_and_sanitize_plan(parsed, payload)


def _reject_non_video_request(payload: PlanRequest) -> None:
    if payload.media_type == MediaType.image:
        raise PlannerError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="当前服务仅支持视频处理",
            detail="收到 image 请求，请使用 media_type=video",
        )
    text = payload.user_request.lower()
    if any(word in text for word in ("图片", "图像", "照片", "image", "photo")):
        raise PlannerError(
            code="UNSUPPORTED_MEDIA_TYPE",
            message="当前服务仅支持视频处理",
            detail="请求内容识别为图片处理，请改为视频处理需求",
        )
