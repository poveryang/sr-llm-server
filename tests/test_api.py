from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

import app.security as security_module
from app.llm_client import LLMClientError
from app.main import app


client = TestClient(app)


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_plan_pdf_example_sd_to_1080p_with_denoise(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMClientError(code="LLM_TIMEOUT", message="timeout", detail="test")

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_001",
            "media_type": "video",
            "user_request": "将这个标清视频提升到1080p，并去除噪点",
            "constraints": {"frame_width": 720, "frame_height": 576},
            "available_tools": ["super_resolution", "denoise"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["message"].startswith("已为你生成")
    assert body["algo_configs"] == {
        "sr_preference": "sr_flashvsr",
        "SuperResolution": "sr576pT1080p",
        "denoise_lnhq_coef": "medium",
    }
    assert body["output"] == {"container": "MP4"}


def test_plan_prefers_llm_valid_json(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "algo_configs": {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT2160p",
            "denoise_lnhq_coef": "high"
          },
          "output": {"container": "MOV"}
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_llm_ok",
            "media_type": "video",
            "user_request": "1080p 转 4K 并强力去噪",
            "constraints": {},
            "available_tools": ["super_resolution", "denoise"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["algo_configs"]["SuperResolution"] == "sr1080pT2160p"
    assert body["algo_configs"]["denoise_lnhq_coef"] == "high"
    assert body["output"]["container"] == "MOV"


def test_plan_llm_invalid_json_fallback(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return "{ not-a-valid-json"

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_llm_bad_json",
            "media_type": "video",
            "user_request": "视频超分 4K",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["algo_configs"]["SuperResolution"] == "sr1080pT2160p"


def test_plan_strips_unavailable_feature_params(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "algo_configs": {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT2160p",
            "ColorGamut": "cgSdr2Hdr",
            "cgHdr_convert_curve": "cgHdr_Hlg"
          },
          "output": {"container": "MP4"}
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_strip_hdr",
            "media_type": "video",
            "user_request": "1080p 转 4K 并转 HDR",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert "ColorGamut" not in body["algo_configs"]


def test_plan_removes_contrast_when_hdr_present(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "algo_configs": {
            "ColorGamut": "cgSdr2Hdr",
            "cgHdr_convert_curve": "cgHdr_Hlg",
            "contrast_factor": 10
          },
          "output": {"container": "MP4"}
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_hdr_no_contrast",
            "media_type": "video",
            "user_request": "SDR 转 HDR",
            "constraints": {},
            "available_tools": ["hdr_conversion", "color_adjustment"],
        },
    )
    body = response.json()
    assert body["ok"] is True
    assert "contrast_factor" not in body["algo_configs"]
    assert body["algo_configs"]["ColorGamut"] == "cgSdr2Hdr"


def test_plan_customize_requires_even_resolution(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return """
        {
          "algo_configs": {
            "sr_preference": "sr_frame",
            "SuperResolution": "customize",
            "target_width": 2559,
            "target_height": 1439
          },
          "output": {"container": "MP4"}
        }
        """

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_customize_even",
            "media_type": "video",
            "user_request": "自定义输出 2K",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert body["ok"] is True
    assert body["algo_configs"]["target_width"] == 2560
    assert body["algo_configs"]["target_height"] == 1440


def test_plan_dn_edvr_forbidden_without_resolution() -> None:
    response = client.post(
        "/plan",
        json={
            "request_id": "req_no_edvr",
            "media_type": "video",
            "user_request": "去噪并增强去噪",
            "constraints": {},
            "available_tools": ["denoise"],
        },
    )
    body = response.json()
    assert body["ok"] is True
    assert "dn_edvr" not in body["algo_configs"]


def test_plan_empty_plan_returns_false(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return '{"algo_configs": {}, "output": {"container": "MP4"}}'

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_empty",
            "media_type": "video",
            "user_request": "随便处理一下",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] in ("EMPTY_PLAN", "UNSUPPORTED_REQUEST")


def test_plan_missing_available_capability() -> None:
    response = client.post(
        "/plan",
        json={
            "request_id": "req_002",
            "media_type": "video",
            "user_request": "视频超分 4K",
            "constraints": {},
            "available_tools": ["denoise"],
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "UNSUPPORTED_REQUEST"


def test_plan_llm_timeout_fallback(monkeypatch) -> None:
    async def fake_complete_json(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMClientError(code="LLM_TIMEOUT", message="LLM 请求超时", detail="timeout")

    monkeypatch.setattr("app.llm_client.LLMClient.complete_json", fake_complete_json)
    response = client.post(
        "/plan",
        json={
            "request_id": "req_llm_timeout",
            "media_type": "video",
            "user_request": "视频超分 4K",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["algo_configs"]["SuperResolution"] == "sr1080pT2160p"


def test_plan_auth_required(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "get_settings",
        lambda: SimpleNamespace(api_token="secret-token"),
    )
    response = client.post(
        "/plan",
        json={
            "request_id": "req_auth_required",
            "media_type": "video",
            "user_request": "视频超分 4K",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    assert response.status_code == 401


def test_plan_auth_optional_when_empty_token(monkeypatch) -> None:
    monkeypatch.setattr(
        security_module,
        "get_settings",
        lambda: SimpleNamespace(api_token=""),
    )
    response = client.post(
        "/plan",
        json={
            "request_id": "req_auth_optional",
            "media_type": "video",
            "user_request": "视频超分 4K",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    assert response.status_code == 200


def test_plan_rejects_image_request() -> None:
    response = client.post(
        "/plan",
        json={
            "request_id": "req_image_not_supported",
            "media_type": "image",
            "user_request": "图片超分两倍",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"


def test_plan_rejects_image_semantic_request() -> None:
    response = client.post(
        "/plan",
        json={
            "request_id": "req_image_semantic",
            "media_type": "unknown",
            "user_request": "请把这张图片变清晰一点",
            "constraints": {},
            "available_tools": ["super_resolution"],
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
