from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

import app.security as security_module
import app.tool_registry as tool_registry_module
from app.llm_client import LLMClientError
from app.main import app


client = TestClient(app)


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_plan_pipeline_video_sr_and_denoise() -> None:
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_001",
            "media_type": "video",
            "user_request": "视频超分两倍，并尽量降低噪声",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution", "video_denoise"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]["primary_goal"] == "super_resolution"
    assert [step["tool"] for step in body["plan"]["pipeline"]] == [
        "video_denoise",
        "video_super_resolution",
    ]
    assert body["plan"]["pipeline"][1]["params"]["scale"] == 2


def test_plan_pipeline_prefers_llm_valid_json(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "task_type": "video_enhancement",
          "primary_goal": "super_resolution",
          "secondary_goals": ["denoise"],
          "media_type": "video",
          "pipeline": [
            {
              "step_id": 1,
              "tool": "video_denoise",
              "model": "",
              "params": {},
              "reason": "先去噪"
            },
            {
              "step_id": 2,
              "tool": "video_super_resolution",
              "model": "",
              "params": {"scale": 2},
              "reason": "再超分"
            }
          ]
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_llm_ok",
            "media_type": "video",
            "user_request": "视频超分两倍并去噪",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution", "video_denoise"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert [step["tool"] for step in body["plan"]["pipeline"]] == [
        "video_denoise",
        "video_super_resolution",
    ]


def test_plan_pipeline_llm_markdown_wrapped_json(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """```json
{
  "task_type": "video_enhancement",
  "primary_goal": "super_resolution",
  "secondary_goals": [],
  "media_type": "video",
  "pipeline": [
    {"step_id": 1, "tool": "video_super_resolution", "model": "", "params": {"scale": 2}, "reason": "按需超分"}
  ]
}
```"""

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_llm_markdown",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]["pipeline"][0]["tool"] == "video_super_resolution"


def test_plan_pipeline_llm_invalid_json_fallback(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return "{ not-a-valid-json"

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_llm_bad_json",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]["pipeline"][0]["tool"] == "video_super_resolution"


def test_plan_pipeline_llm_unavailable_tool_then_no_available_tool(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "task_type": "video_enhancement",
          "primary_goal": "super_resolution",
          "secondary_goals": [],
          "media_type": "video",
          "pipeline": [
            {
              "step_id": 1,
              "tool": "video_super_resolution",
              "model": "",
              "params": {"scale": 2},
              "reason": "超分"
            }
          ]
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_llm_bad_tool",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_denoise"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "NO_AVAILABLE_TOOL"


def test_plan_pipeline_llm_timeout_fallback(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMClientError(code="LLM_TIMEOUT", message="LLM 请求超时", detail="timeout")

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_llm_timeout",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]["pipeline"][0]["tool"] == "video_super_resolution"


def test_plan_pipeline_auth_required(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "get_settings",
        lambda: SimpleNamespace(api_token="secret-token"),
    )
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_auth_required",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    assert response.status_code == 401


def test_plan_pipeline_auth_optional_when_empty_token(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "get_settings",
        lambda: SimpleNamespace(api_token=""),
    )
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_auth_optional",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    assert response.status_code == 200


def test_plan_pipeline_missing_tool() -> None:
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_002",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_denoise"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "NO_AVAILABLE_TOOL"


def test_plan_pipeline_selects_flashvsr_in_super_resolution_branch() -> None:
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_flashvsr_pipeline",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["Node_FlashVSR"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["plan"]["pipeline"][0]["tool"] == "Node_FlashVSR"


def test_plan_engine_nodes_video_sr_and_denoise() -> None:
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_001",
            "media_type": "video",
            "user_request": "视频超分两倍，并尽量降低噪声",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution", "video_denoise"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert [node["tool"] for node in body["nodes"]] == [
        "video_denoise",
        "video_super_resolution",
    ]
    assert body["nodes"][1]["node_type"] == "Node_VSR"
    assert body["nodes"][1]["node_config"]["scale"] == 2


def test_plan_engine_nodes_supports_flashvsr() -> None:
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_flashvsr",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["Node_FlashVSR"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["nodes"][0]["tool"] == "Node_FlashVSR"
    assert body["nodes"][0]["node_type"] == "Node_FlashVSR"
    assert body["nodes"][0]["node_config"]["scale"] == 2


def test_plan_engine_nodes_llm_invalid_json_fallback(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return "{ not-a-valid-json"

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_fallback",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["nodes"][0]["node_type"] == "Node_VSR"


def test_plan_engine_nodes_registry_missing(monkeypatch) -> None:
    monkeypatch.delitem(tool_registry_module.TOOL_REGISTRY, "video_super_resolution", raising=False)
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_missing_registry",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "TOOL_REGISTRY_MISSING"


def test_plan_engine_nodes_auth_required(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "get_settings",
        lambda: SimpleNamespace(api_token="secret-token"),
    )
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_auth_required",
            "media_type": "video",
            "user_request": "视频超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    assert response.status_code == 401


def test_plan_pipeline_rejects_image_request() -> None:
    response = client.post(
        "/plan_pipeline",
        json={
            "request_id": "req_image_not_supported",
            "media_type": "image",
            "user_request": "图片超分两倍",
            "constraints": {"scale": 2},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_plan_engine_nodes_rejects_image_semantic_request() -> None:
    response = client.post(
        "/plan_engine_nodes",
        json={
            "request_id": "req_nodes_image_not_supported",
            "media_type": "unknown",
            "user_request": "请把这张图片变清晰一点",
            "constraints": {},
            "available_tools": ["video_super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

