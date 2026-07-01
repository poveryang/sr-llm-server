from __future__ import annotations

ALL_FEATURES: tuple[str, ...] = (
    "super_resolution",
    "deinterlace",
    "denoise",
    "decompression",
    "color_adjustment",
    "hdr_conversion",
    "color_space",
    "frame_interpolation",
)

FEATURE_PARAM_KEYS: dict[str, frozenset[str]] = {
    "super_resolution": frozenset(
        {
            "sr_preference",
            "SuperResolution",
            "target_width",
            "target_height",
            "SizeCompatible",
        }
    ),
    "deinterlace": frozenset({"DeInterlace", "fps_double"}),
    "denoise": frozenset({"denoise_lnhq_coef", "dn_edvr"}),
    "decompression": frozenset({"DeCompression"}),
    "color_adjustment": frozenset(
        {"saturation_factor", "contrast_factor", "brightness_factor"}
    ),
    "hdr_conversion": frozenset(
        {"ColorGamut", "cgHdr_convert_curve", "hdr_high", "terminal_max_light"}
    ),
    "color_space": frozenset({"color_space"}),
    "frame_interpolation": frozenset({"frame_method", "Interpolate"}),
}

PARAM_TO_FEATURE: dict[str, str] = {
    param: feature
    for feature, params in FEATURE_PARAM_KEYS.items()
    for param in params
}

PLATFORM_FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "block_height",
        "block_width",
        "overlap",
        "buffer_size",
        "single_frame",
        "pix_fmt",
        "mode",
        "scale",
        "encoder_name",
        "enable_accel",
        "profile",
        "level",
        "bitrate_ctrl",
        "bitrate",
        "field_order",
        "audio_encoder_name",
        "audio_bitrate_ctrl",
        "sample_rate",
        "channel_layout",
    }
)

CONTAINER_OPTIONS: tuple[str, ...] = ("MP4", "MXF OP1a", "TS", "FLV", "MOV")

DEFAULT_CONTAINER = "MP4"


def resolve_available_features(available_tools: list[str]) -> set[str]:
    if not available_tools:
        return set(ALL_FEATURES)
    return {tool for tool in available_tools if tool in FEATURE_PARAM_KEYS}
