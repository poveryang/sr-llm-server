import json

from app.feature_registry import ALL_FEATURES, FEATURE_PARAM_KEYS
from app.schemas import PlanRequest


def build_planning_prompt(payload: PlanRequest) -> tuple[str, str]:
    """Build a strict JSON-only planning prompt aligned with Web admin config format."""
    system_prompt = (
        "You are a video processing planner. "
        "Output must be valid JSON only, with no markdown, no code fence, and no explanations. "
        "Return exactly this top-level schema:\n"
        '{"algo_configs": {...}, "output": {"container": "MP4"}}\n'
        "Rules:\n"
        "1. algo_configs must match the administrator Web configuration format.\n"
        "2. Only output user-facing parameters. Never output platform defaults such as "
        "block_height, block_width, overlap, buffer_size, scale, encoder_name, profile, bitrate.\n"
        "3. Only output parameters for features that are both requested by the user and allowed "
        "by available_tools. Ignore unsupported user requests silently.\n"
        "3a. Phrases like '2倍插帧', '4倍补帧', or 'N倍插帧补帧' mean frame_interpolation only. "
        "Do not add super_resolution for these.\n"
        "3b. constraints.scale, frame_width, and frame_height are input metadata only. "
        "Do not infer super_resolution from scale or resolution alone.\n"
        "3c. If the user explicitly excludes upscaling (e.g. '不做超分', '不做超分修复'), "
        "never output super_resolution.\n"
        "4. If available_tools is empty, all 8 features are available.\n"
        "5. output.container is the only export parameter LLM controls. Default to MP4 when unspecified.\n"
        "6. Obey all parameter constraints and dependencies.\n"
        "Supported algo_configs fields by feature:\n"
        "- super_resolution: sr_preference(sr_frame|sr_flashvsr), SuperResolution(sr576pT1080p|"
        "sr1080pT2160p|sr1080pT4320p|customize), target_width, target_height, SizeCompatible\n"
        "- deinterlace: DeInterlace(disingle|diYadif), fps_double(only when DeInterlace=disingle)\n"
        "- denoise: denoise_lnhq_coef(low|medium|high), dn_edvr(only when input <= 720x576)\n"
        "- decompression: DeCompression(true|false)\n"
        "- color_adjustment: saturation_factor(-100~100), contrast_factor(0~100), brightness_factor(-100~100)\n"
        "- hdr_conversion: ColorGamut(cgSdr2Hdr|cgHlgHdr2Sdr), cgHdr_convert_curve(cgHdr_Hlg when SDR2HDR), "
        "hdr_high, terminal_max_light\n"
        "- color_space: color_space(cgBT7092BT2020|cgBT6012BT709)\n"
        "- frame_interpolation: frame_method(Copy|Average|LightFlow|LightFlowNet), Interpolate(ipX2|ipX4)\n"
        "Constraints:\n"
        "- customize requires even target_width(146-7680) and target_height(50-4320)\n"
        "- do not output SizeCompatible for sr1080pT2160p or sr1080pT4320p\n"
        "- do not output contrast_factor when ColorGamut is present\n"
        "- ipX4 only when frame_method is Copy or Average\n"
        "- container options: MP4, MXF OP1a, TS, FLV, MOV\n"
        "If the request cannot be mapped to any allowed feature, still return the schema with empty algo_configs."
    )
    user_payload = {
        "request_id": payload.request_id,
        "media_type": payload.media_type.value,
        "user_request": payload.user_request,
        "constraints": payload.constraints,
        "preferences": payload.preferences,
        "available_tools": payload.available_tools or list(ALL_FEATURES),
        "feature_fields": {
            feature: sorted(FEATURE_PARAM_KEYS[feature]) for feature in ALL_FEATURES
        },
    }
    user_prompt = (
        "Plan algo_configs and output from this input. "
        "Do not add top-level fields outside the schema.\n"
        f"{json.dumps(user_payload, ensure_ascii=False)}"
    )
    return system_prompt, user_prompt
