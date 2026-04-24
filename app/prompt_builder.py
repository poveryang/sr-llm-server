import json

from app.schemas import PlanPipelineRequest
from app.tool_registry import get_tool_definitions


def build_planning_prompt(payload: PlanPipelineRequest) -> tuple[str, str]:
    """Build a strict JSON-only planning prompt for LLM."""
    system_prompt = (
        "You are a media processing planner for image/video enhancement. "
        "Output must be valid JSON only, with no markdown, no code fence, and no explanations. "
        "Return a single JSON object matching this schema:\n"
        "{"
        '"task_type": "string", '
        '"primary_goal": "string", '
        '"secondary_goals": ["string"], '
        '"media_type": "image|video|unknown", '
        '"pipeline": ['
        '{"step_id": 1, "tool": "string", "model": "string", "params": {}, "reason": "string"}'
        "]"
        "}.\n"
        "Rules: pipeline must be non-empty, step_id must start from 1 and increase by 1, "
        "tool must be chosen only from available_tools. "
        "If request cannot be satisfied, still return best-effort valid JSON plan using available_tools only."
    )
    user_payload = {
        "request_id": payload.request_id,
        "media_type": payload.media_type.value,
        "user_request": payload.user_request,
        "constraints": payload.constraints,
        "preferences": payload.preferences,
        "available_tools": payload.available_tools,
        "tool_definitions": payload.tool_definitions or get_tool_definitions(payload.available_tools),
    }
    user_prompt = (
        "Plan a pipeline from this input. "
        "Do not add fields outside schema.\n"
        f"{json.dumps(user_payload, ensure_ascii=False)}"
    )
    return system_prompt, user_prompt

