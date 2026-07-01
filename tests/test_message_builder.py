from app.message_builder import build_plan_message


def test_build_plan_message_pdf_example() -> None:
    message = build_plan_message(
        {
            "sr_preference": "sr_flashvsr",
            "SuperResolution": "sr576pT1080p",
            "denoise_lnhq_coef": "medium",
        },
        {"container": "MP4"},
    )
    assert message.startswith("已为你生成3个处理步骤：")
    assert "选择DV影像修复模式" in message
    assert "设置输出分辨率为1080p" in message
    assert "设置降噪为中强度" in message
    assert "算法：" in message


def test_build_plan_message_excel_hdr_scenario() -> None:
    message = build_plan_message(
        {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT2160p",
            "ColorGamut": "cgSdr2Hdr",
            "terminal_max_light": 600,
            "saturation_factor": 15,
            "denoise_lnhq_coef": "low",
        },
        {"container": "MP4"},
    )
    assert "已为你生成5个处理步骤：" in message
    assert "设置视频超分输出为4K分辨率" in message
    assert "启用SDR转HDR动态范围转换" in message
    assert "配置显示峰值亮度为600nit" in message
    assert "设置降噪为低强度" in message


def test_build_plan_message_includes_export_format() -> None:
    message = build_plan_message(
        {
            "sr_preference": "sr_frame",
            "SuperResolution": "sr1080pT2160p",
        },
        {"container": "MOV"},
    )
    assert "设置视频导出格式为MOV" in message
    assert "设置导出容器为MOV" in message
