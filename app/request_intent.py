from __future__ import annotations

import re

INTERPOLATION_HINTS = ("插帧", "补帧", "帧率", "interpolat")
SUPER_RESOLUTION_EXPLICIT_HINTS = (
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
    "uhd",
    "修复",
)
SUPER_RESOLUTION_EXCLUSION_PATTERNS = (
    r"不(?:做|要|需|用|用)?超分",
    r"别超分",
    r"无需超分",
    r"不需超分",
    r"不要超分",
    r"不做超分修复",
    r"不要超分修复",
    r"不(?:做|要|需)?(?:做)?修复",
    r"no\s+super[\s-]?res",
)


def is_super_resolution_excluded(user_request: str) -> bool:
    text = user_request.lower()
    return any(re.search(pattern, text) for pattern in SUPER_RESOLUTION_EXCLUSION_PATTERNS)


def has_positive_super_resolution_intent(user_request: str) -> bool:
    text = user_request.lower()
    if is_super_resolution_excluded(text):
        return False
    return any(hint in text for hint in SUPER_RESOLUTION_EXPLICIT_HINTS)


def is_interpolation_only_request(user_request: str) -> bool:
    """True when the user asks for frame interpolation without explicit upscaling intent."""
    text = user_request.lower()
    if not any(hint in text for hint in INTERPOLATION_HINTS):
        return False
    if is_super_resolution_excluded(text):
        return True
    return not has_positive_super_resolution_intent(text)
