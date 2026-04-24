from __future__ import annotations

import json

from app.validators import PlannerError


def parse_llm_plan_json(raw_text: str) -> dict:
    text = raw_text.strip()
    if not text:
        raise PlannerError(
            code="LLM_INVALID_JSON",
            message="LLM 输出为空",
            detail="模型未返回可解析的 JSON 内容",
        )

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    extracted = _extract_first_json_object(text)
    if extracted is None:
        raise PlannerError(
            code="LLM_INVALID_JSON",
            message="LLM 输出不是合法 JSON",
            detail=text[:500],
        )
    return extracted


def _extract_first_json_object(text: str) -> dict | None:
    start_index = text.find("{")
    while start_index >= 0:
        depth = 0
        in_string = False
        escape = False
        for index in range(start_index, len(text)):
            ch = text[index]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue

            if ch == '"':
                in_string = True
                continue
            if ch == "{":
                depth += 1
                continue
            if ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start_index : index + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict):
                            return parsed
                    except json.JSONDecodeError:
                        break
        start_index = text.find("{", start_index + 1)
    return None
