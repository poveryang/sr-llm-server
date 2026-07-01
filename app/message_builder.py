from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.feature_registry import DEFAULT_CONTAINER, FEATURE_PARAM_KEYS


@dataclass(frozen=True)
class MessageStep:
    user_line: str
    algo_line: str


_DENOISE_LABELS = {"low": "低强度", "medium": "中强度", "high": "高强度"}
_SIZE_COMPAT_LABELS = {
    "add_black_border": "加黑边",
    "cropping": "裁剪",
    "stretching": "拉伸",
}
_FRAME_METHOD_LABELS = {
    "Copy": "帧复制",
    "Average": "帧平均",
    "LightFlow": "光流插帧",
    "LightFlowNet": "光流网络插帧",
}


def build_plan_message(algo_configs: dict[str, Any], output: dict[str, Any] | None = None) -> str:
    steps: list[MessageStep] = []
    steps.extend(_super_resolution_steps(algo_configs))
    steps.extend(_deinterlace_steps(algo_configs))
    steps.extend(_denoise_steps(algo_configs))
    steps.extend(_decompression_steps(algo_configs))
    steps.extend(_color_adjustment_steps(algo_configs))
    steps.extend(_hdr_conversion_steps(algo_configs))
    steps.extend(_color_space_steps(algo_configs))
    steps.extend(_frame_interpolation_steps(algo_configs))
    steps.extend(_output_steps(output or {}))

    if not steps:
        return "已为你生成0个处理步骤："

    user_lines = "\n".join(f"{index}. {step.user_line}" for index, step in enumerate(steps, start=1))
    algo_lines = "\n".join(f"{index}. {step.algo_line}" for index, step in enumerate(steps, start=1))
    return f"已为你生成{len(steps)}个处理步骤：\n{user_lines}\n算法：\n{algo_lines}"


def _has_feature(algo_configs: dict[str, Any], feature: str) -> bool:
    return any(key in algo_configs for key in FEATURE_PARAM_KEYS[feature])


def _super_resolution_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if not _has_feature(algo_configs, "super_resolution"):
        return []

    steps: list[MessageStep] = []
    preference = algo_configs.get("sr_preference")
    resolution = algo_configs.get("SuperResolution")

    if preference == "sr_flashvsr":
        steps.append(
            MessageStep(
                user_line="为视频选择DV影像修复AI模型进行处理",
                algo_line="选择DV影像修复模式",
            )
        )

    resolution_user, resolution_algo = _describe_super_resolution(resolution, algo_configs)
    steps.append(MessageStep(user_line=resolution_user, algo_line=resolution_algo))

    size_compatible = algo_configs.get("SizeCompatible")
    if size_compatible in _SIZE_COMPAT_LABELS:
        label = _SIZE_COMPAT_LABELS[size_compatible]
        steps.append(
            MessageStep(
                user_line=f"设置视频画面尺寸适配模式，应用{label}进行画面适配",
                algo_line=f"设置画面适配方式为{label}",
            )
        )
    return steps


def _describe_super_resolution(
    resolution: str | None,
    algo_configs: dict[str, Any],
) -> tuple[str, str]:
    if resolution == "sr576pT1080p":
        return (
            "设置视频超分输出为1080p分辨率",
            "设置输出分辨率为1080p",
        )
    if resolution == "sr1080pT2160p":
        return (
            "设置视频超分输出为4K分辨率",
            "设置输出分辨率为4K",
        )
    if resolution == "sr1080pT4320p":
        return (
            "设置视频超分输出为8K分辨率",
            "设置输出分辨率为8K",
        )
    if resolution == "customize":
        width = algo_configs.get("target_width")
        height = algo_configs.get("target_height")
        return (
            f"设置视频超分输出为自定义分辨率 {width}x{height}",
            f"设置输出分辨率为{width}x{height}",
        )
    return (
        "提高分辨率以增强视觉清晰度",
        "设置超分输出模式",
    )


def _deinterlace_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if not _has_feature(algo_configs, "deinterlace"):
        return []

    method = algo_configs.get("DeInterlace")
    if method == "diYadif":
        user_line = "启用基于深度的去交错算法消除画面横纹"
        algo_line = "启用基于深度的去交错算法"
    else:
        user_line = "配置视频去交错处理，消除画面隔行横纹"
        algo_line = "启用单场去交错算法"

    if algo_configs.get("fps_double"):
        user_line = f"{user_line}，并启用帧率翻倍"
        algo_line = f"{algo_line}，启用帧率翻倍"

    return [MessageStep(user_line=user_line, algo_line=algo_line)]


def _denoise_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if not _has_feature(algo_configs, "denoise"):
        return []

    strength = algo_configs.get("denoise_lnhq_coef", "medium")
    label = _DENOISE_LABELS.get(str(strength), "中强度")
    steps = [
        MessageStep(
            user_line=f"对视频应用{label}降噪，去除画面噪点",
            algo_line=f"设置降噪为{label}",
        )
    ]
    if algo_configs.get("dn_edvr"):
        steps.append(
            MessageStep(
                user_line="开启增强去噪模式，进一步抑制画面颗粒感",
                algo_line="启用增强去噪模式",
            )
        )
    return steps


def _decompression_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if algo_configs.get("DeCompression"):
        return [
            MessageStep(
                user_line="启用去压缩伪影处理，降低压缩块效应",
                algo_line="启用去压缩伪影处理",
            )
        ]
    return []


def _color_adjustment_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    steps: list[MessageStep] = []
    saturation = algo_configs.get("saturation_factor")
    if saturation is not None:
        if saturation > 0:
            user_line = "调高视频画面色彩饱和度"
            algo_line = "在-100到100范围内调高色彩饱和度"
        elif saturation < 0:
            user_line = "降低视频画面色彩饱和度"
            algo_line = "在-100到100范围内降低色彩饱和度"
        else:
            user_line = "保持视频画面色彩饱和度不变"
            algo_line = "设置色彩饱和度为0"
        steps.append(MessageStep(user_line=user_line, algo_line=algo_line))

    contrast = algo_configs.get("contrast_factor")
    if contrast is not None:
        steps.append(
            MessageStep(
                user_line="调整视频画面对比度",
                algo_line=f"设置对比度为{contrast}",
            )
        )

    brightness = algo_configs.get("brightness_factor")
    if brightness is not None:
        if brightness > 0:
            user_line = "提高视频画面亮度"
            algo_line = "在-100到100范围内提高画面亮度"
        elif brightness < 0:
            user_line = "降低视频画面亮度"
            algo_line = "在-100到100范围内降低画面亮度"
        else:
            user_line = "保持视频画面亮度不变"
            algo_line = "设置画面亮度为0"
        steps.append(MessageStep(user_line=user_line, algo_line=algo_line))
    return steps


def _hdr_conversion_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if not _has_feature(algo_configs, "hdr_conversion"):
        return []

    steps: list[MessageStep] = []
    color_gamut = algo_configs.get("ColorGamut")
    if color_gamut == "cgSdr2Hdr":
        steps.append(
            MessageStep(
                user_line="启用SDR转HDR动态范围转换",
                algo_line="启用SDR转HDR动态范围转换",
            )
        )
    elif color_gamut == "cgHlgHdr2Sdr":
        steps.append(
            MessageStep(
                user_line="启用HLG HDR转SDR动态范围转换",
                algo_line="启用HLG HDR转SDR转换",
            )
        )

    terminal_max_light = algo_configs.get("terminal_max_light")
    if terminal_max_light is not None:
        steps.append(
            MessageStep(
                user_line=f"配置目标播放终端屏幕峰值亮度为{terminal_max_light}nit",
                algo_line=f"配置显示峰值亮度为{terminal_max_light}nit",
            )
        )
    return steps


def _color_space_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    color_space = algo_configs.get("color_space")
    if color_space == "cgBT7092BT2020":
        return [
            MessageStep(
                user_line="配置色域从BT.709转换到BT.2020",
                algo_line="设置色域转换为BT.709到BT.2020",
            )
        ]
    if color_space == "cgBT6012BT709":
        return [
            MessageStep(
                user_line="配置色域从BT.601转换到BT.709",
                algo_line="设置色域转换为BT.601到BT.709",
            )
        ]
    return []


def _frame_interpolation_steps(algo_configs: dict[str, Any]) -> list[MessageStep]:
    if not _has_feature(algo_configs, "frame_interpolation"):
        return []

    interpolate = algo_configs.get("Interpolate")
    method = algo_configs.get("frame_method")
    method_label = _FRAME_METHOD_LABELS.get(str(method), "插帧")
    if interpolate == "ipX4":
        return [
            MessageStep(
                user_line=f"启用4倍插帧补帧，让画面更流畅（{method_label}）",
                algo_line=f"启用4倍插帧补帧（{method}）",
            )
        ]
    return [
        MessageStep(
            user_line=f"启用2倍插帧补帧，让画面更流畅（{method_label}）",
            algo_line="启用2倍插帧补帧",
        )
    ]


def _output_steps(output: dict[str, Any]) -> list[MessageStep]:
    container = output.get("container", DEFAULT_CONTAINER)
    if container == DEFAULT_CONTAINER:
        return []
    return [
        MessageStep(
            user_line=f"设置视频导出格式为{container}",
            algo_line=f"设置导出容器为{container}",
        )
    ]
