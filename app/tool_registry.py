from __future__ import annotations

from typing import Any


TOOL_REGISTRY: dict[str, dict[str, Any]] = {
    "video_super_resolution": {
        "engine_node_type": "Node_VSR",
        "default_params": {
            "mode": None,
            "scale": 2,
            "pix_fmt": None,
            "block_height": 720,
            "block_width": 1280,
            "overlap": 20,
            "buffer_size": 5,
        },
    },
    "video_denoise": {
        "engine_node_type": "Node_Denoise",
        "default_params": {
            "mode": "FDN",
            "noise_level": 8,
            "block_height": 1080,
            "block_width": 1920,
            "overlap": 20,
            "buffer_size": 5,
        },
    },
    "video_deblock": {
        "engine_node_type": "Node_Deblocking",
        "default_params": {
            "mode": "LAPAR",
            "block_height": 1080,
            "block_width": 1920,
            "overlap": 20,
            "buffer_size": 5,
        },
    },
    "Node_PG": {
        "engine_node_type": "Node_PG",
        "default_params": {
            "mode": None,
            "single_frame": False,
            "scale": 2,
            "pix_fmt": None,
            "block_height": 572,
            "block_width": 720,
            "overlap": 20,
            "buffer_size": 5,
        },
    },
    "video_enhance": {
        "engine_node_type": "Node_FlashVSR",
        "default_params": {
            "input_w": 960,
            "input_h": 512,
            "target_w": None,
            "target_h": None,
            "scale": 2.0,
            "chunk_frames": 117,
            "overlap_frames": 16,
        },
    },
}

TOOL_ALIASES: dict[str, str] = {
    "NODE_FLASHVSR": "Node_FlashVSR",
}


def get_tool_definitions(tools: list[str]) -> list[dict[str, Any]]:
    definitions: list[dict[str, Any]] = []
    for tool in tools:
        metadata = TOOL_REGISTRY.get(tool, {})
        definitions.append(
            {
                "tool": tool,
                "engine_node_type": metadata.get("engine_node_type", ""),
                "default_params": metadata.get("default_params", {}),
            }
        )
    return definitions


def get_tool_metadata(tool: str) -> dict[str, Any] | None:
    canonical_tool = TOOL_ALIASES.get(tool, tool)
    return TOOL_REGISTRY.get(canonical_tool)

