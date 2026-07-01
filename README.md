# LLM Server 部署指南（sr-llm-server）

目标：在一台可用 GPU 的机器上部署 `sr-llm-server`，外部通过 HTTP 调用并获得与管理员 Web 配置一致的 `algo_configs` 结果。

## 1. 当前可交付范围

- 服务接口：
  - `GET /healthz`（健康检查）
  - `POST /plan`（返回 `algo_configs` + `output`）
- 运行模式：
  - LLM 优先（OpenAI-compatible）
  - LLM 失败自动回退规则 planner
- 输出格式：
  - 与《LLM Server 对接规范》一致
  - 返回 `algo_configs` + `output` + `message`（智能助手话术）
- 媒体范围：
  - 仅支持视频请求（图片请求会被拒绝）

## 2. 机器与环境要求

- OS：Linux / WSL2（推荐 Ubuntu）
- Docker + Docker Compose（v2）
- NVIDIA 驱动可用，容器可见 GPU（`nvidia-container-toolkit`）
- **建议显存：8GB+**（默认使用 Qwen2.5-3B-Instruct-AWQ，vLLM 进程约占用 5–7GB）

## 3. 快速部署（推荐）

### 3.1 下载模型（宿主机）

默认使用 **Qwen2.5-3B-Instruct-AWQ**（约 2.6GB）。

```bash
pip install -U huggingface_hub
mkdir -p /home/yjunj/ai-llm/models

hf download Qwen/Qwen2.5-3B-Instruct-AWQ \
  --local-dir /home/yjunj/ai-llm/models/Qwen2.5-3B-Instruct-AWQ
```

### 3.2 配置环境变量

```bash
cp .env.example .env
```

重点项：

```env
API_TOKEN=yjunj-qwen-llm-demo
LLM_MODEL=qwen2.5-3b-instruct
MODEL_HOST_DIR=/home/yjunj/ai-llm/models
VLLM_MODEL_SUBDIR=Qwen2.5-3B-Instruct-AWQ
VLLM_GPU_MEMORY_UTILIZATION=0.24
CUDA_VISIBLE_DEVICES=0
```

### 3.3 启动

```bash
docker compose --profile llm up -d --build
docker compose --profile llm ps
```

## 4. 软件侧调用接口

### 请求示例

```bash
curl -X POST http://127.0.0.1:9000/plan \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer yjunj-qwen-llm-demo" \
  -d '{
    "request_id": "req_001",
    "media_type": "video",
    "user_request": "将这个标清视频提升到1080p，并去除噪点",
    "constraints": {"frame_width": 720, "frame_height": 576},
    "available_tools": ["super_resolution", "denoise"]
  }'
```

### 成功响应示例

```json
{
  "ok": true,
  "request_id": "req_001",
  "plan_version": "v1",
  "message": "已为你生成3个处理步骤：\n1. 为视频选择DV影像修复AI模型进行处理\n2. 设置视频超分输出为1080p分辨率\n3. 对视频应用中强度降噪，去除画面噪点\n算法：\n1. 选择DV影像修复模式\n2. 设置输出分辨率为1080p\n3. 设置降噪为中强度",
  "algo_configs": {
    "sr_preference": "sr_flashvsr",
    "SuperResolution": "sr576pT1080p",
    "denoise_lnhq_coef": "medium"
  },
  "output": {
    "container": "MP4"
  },
  "error": null
}
```

### 请求字段

| 字段 | 说明 |
|------|------|
| `request_id` | 必填，请求追踪 ID |
| `media_type` | `video` / `image` / `unknown`，当前仅接受 video |
| `user_request` | 用户自然语言需求 |
| `constraints` | 约束，如 `frame_width`、`frame_height` |
| `available_tools` | 功能标识列表；为空时默认 8 大功能均可用 |

### `available_tools` 功能标识

| 标识 | 功能 |
|------|------|
| `super_resolution` | 超分 |
| `deinterlace` | 去交错 |
| `denoise` | 去噪 |
| `decompression` | 去压缩伪影 |
| `color_adjustment` | 色彩调整 |
| `hdr_conversion` | HDR 转换 |
| `color_space` | 色域转换 |
| `frame_interpolation` | 帧率插值 |

### 常见错误码

| code | 含义 |
|------|------|
| `UNSUPPORTED_MEDIA_TYPE` | 图片或图片语义请求 |
| `UNSUPPORTED_REQUEST` | 无法识别或未启用对应功能 |
| `EMPTY_PLAN` | 未生成任何有效 `algo_configs` |
| `INVALID_PLAN` | 参数约束不满足 |
| `PLAN_SCHEMA_INVALID` | LLM 输出结构无效 |
| `INVALID_OUTPUT` | `container` 非法 |
| `INTERNAL_ERROR` | 服务内部异常 |

## 5. 行为约定

- 未在 `available_tools` 中启用的功能：静默忽略（不输出相关参数）
- `output.container` 未指定时默认 `MP4`
- `dn_edvr` 仅在 `constraints.frame_width/height <= 720×576` 时允许
- 启用 HDR 时自动剔除 `contrast_factor`
- `algo_configs` 为空时返回 `ok=false`

## 6. 健康检查

```bash
curl -sS http://127.0.0.1:9000/healthz
curl -sS http://127.0.0.1:8000/v1/models -H "Authorization: Bearer EMPTY"
```

## 7. 项目结构

```text
.
├── app/
│   ├── feature_registry.py   # 8 大功能与 algo_configs 字段映射
│   ├── message_builder.py    # 按映射表生成智能助手返回话术
│   ├── plan_validator.py     # 约束校验、修正、白名单过滤
│   ├── prompt_builder.py     # LLM 提示词（Web 配置 JSON）
│   ├── fallback.py           # 规则兜底 planner
│   ├── planner.py            # LLM 优先 + fallback 入口
│   ├── schemas.py            # PlanRequest / PlanResponse
│   └── api/routes.py         # /healthz /plan
└── tests/
    ├── conftest.py
    └── test_api.py
```

## 8. 本地测试

```bash
pip install -r requirements.txt pytest
PYTHONPATH=. pytest -q
```
