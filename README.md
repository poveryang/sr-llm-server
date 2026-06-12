# LLM Server部署指南（sr-llm-server）

目标：在一台可用 GPU 的机器上部署 `sr-llm-server`，外部通过 HTTP 调用并获得可执行的 `nodes` 结果。

## 1. 当前可交付范围

- 服务接口：
  - `POST /plan_pipeline`（高层 plan）
  - `POST /plan_engine_nodes`（软件直连建议，返回 `nodes`）
- 运行模式：
  - LLM 优先（OpenAI-compatible）
  - LLM 失败自动回退规则 planner
- 媒体范围：
  - 仅支持视频请求（图片请求会被拒绝）

## 2. 机器与环境要求

- OS：Linux / WSL2（推荐 Ubuntu）
- Docker + Docker Compose（v2）
- NVIDIA 驱动可用，容器可见 GPU（`nvidia-container-toolkit`）
- **建议显存：8GB+**（默认使用 Qwen2.5-3B-Instruct-AWQ，vLLM 进程约占用 5–7GB）

## 3. 快速部署（推荐）

### 3.1 下载模型（宿主机）

默认使用 **Qwen2.5-3B-Instruct-AWQ**（约 2.6GB，中文 + JSON 规划足够，显存占用低）。

模型目录可按本机路径调整，默认示例：

```text
/home/yjunj/ai-llm/models/Qwen2.5-3B-Instruct-AWQ/
```

**Hugging Face CLI（推荐）**

```bash
pip install -U huggingface_hub
mkdir -p /home/yjunj/ai-llm/models

hf download Qwen/Qwen2.5-3B-Instruct-AWQ \
  --local-dir /home/yjunj/ai-llm/models/Qwen2.5-3B-Instruct-AWQ
```

**ModelScope（国内镜像，HF 较慢时）**

```bash
pip install -U modelscope

python -c "from modelscope import snapshot_download; snapshot_download('Qwen/Qwen2.5-3B-Instruct-AWQ', local_dir='/home/yjunj/ai-llm/models/Qwen2.5-3B-Instruct-AWQ')"
```

说明：关键是最终目录名与 `.env` 中 `VLLM_MODEL_SUBDIR` 一致。

### 3.2 配置环境变量

```bash
cp .env.example .env
```

按本机情况修改 `.env` 中以下项：

```env
API_TOKEN=yjunj-qwen-llm-demo          # 软件侧 Bearer Token，自行更换
LLM_MODEL=qwen2.5-3b-instruct
LLM_TIMEOUT=60

MODEL_HOST_DIR=/home/yjunj/ai-llm/models   # 改成你的模型父目录
VLLM_MODEL_SUBDIR=Qwen2.5-3B-Instruct-AWQ
VLLM_MAX_MODEL_LEN=4096
VLLM_GPU_MEMORY_UTILIZATION=0.24       # 24GB 卡约 6GB 占用；见下方调参说明
VLLM_QUANTIZATION=awq
CUDA_VISIBLE_DEVICES=0                 # 多卡时指定空闲 GPU
```

### 3.3 启动

```bash
docker compose --profile llm up -d --build
docker compose --profile llm ps
```

应看到两个容器均为 `Up`：

- `sr-llm-planner`（9000）
- `sr-llm-vllm`（8000）

vLLM 首次加载约 1–2 分钟，日志出现 `Application startup complete` 后可调用。

### 3.4 显存调参

`VLLM_GPU_MEMORY_UTILIZATION` 控制 vLLM 进程在 `nvidia-smi` 中的显存占用（非仅模型权重）：

| 场景 | 建议值 |
|------|--------|
| 24GB 卡，目标 5–7GB 占用 | `0.22` ~ `0.28` |
| 12GB 卡 | `0.50` ~ `0.70` |
| 8GB 卡 | `0.80` ~ `0.90`，必要时 `VLLM_MAX_MODEL_LEN=2048` |

若启动报 `No available memory for the cache blocks`，**调高**该值；若占用过高，**调低**该值后 `docker compose --profile llm up -d vllm` 重启。

## 4. 备选模型

如需更高规划质量，可换 7B AWQ（显存约 11GB+）：

```bash
hf download Qwen/Qwen2.5-7B-Instruct-AWQ \
  --local-dir /home/yjunj/ai-llm/models/Qwen2.5-7B-Instruct-AWQ
```

对应 `.env` 修改：

```env
LLM_MODEL=qwen2.5-7b-instruct
VLLM_MODEL_SUBDIR=Qwen2.5-7B-Instruct-AWQ
VLLM_GPU_MEMORY_UTILIZATION=0.80
VLLM_MAX_MODEL_LEN=8192
```

## 5. 配置环境变量（详细说明）

完整变量见 [`.env.example`](.env.example)。除上文重点项外：

```env
SERVICE_PORT=9000
LLM_BASE_URL=http://vllm:8000/v1    # compose 内网地址，勿改
LLM_API_KEY=EMPTY
VLLM_IMAGE=vllm/vllm-openai:latest
VLLM_PORT=8000
```

## 6. 启动服务

```bash
docker compose --profile llm up -d --build
docker compose --profile llm ps
```

查看日志：

```bash
docker compose --profile llm logs -f --tail=200
```

## 7. 健康检查与联通性

```bash
curl --connect-timeout 5 -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:9000/healthz
```

```bash
curl --connect-timeout 5 -sS -w "\nHTTP %{http_code}\n" \
  http://127.0.0.1:8000/v1/models \
  -H "Authorization: Bearer EMPTY"
```

说明：vLLM 刚启动时偶发 `connection reset` 可重试，待模型预热完成后会稳定 200。

## 8. 软件侧建议调用接口

优先调用 `POST /plan_engine_nodes`，该接口返回软件可直接消费的节点数组（当前不含 Decoder/Encoder）。

### 请求示例

```bash
curl -X POST http://127.0.0.1:9000/plan_engine_nodes \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer yjunj-qwen-llm-demo" \
  -d '{
    "request_id": "req_nodes_001",
    "media_type": "video",
    "user_request": "先对视频进行修复增强，然后对视频超分两倍并去噪",
    "constraints": {"scale": 2},
    "available_tools": ["video_denoise","video_enhance","video_super_resolution"]
  }'
```

### 响应要点

- `ok=true`：读取 `nodes[]`
- `ok=false`：读取 `error.code/message/detail`

常见错误码：

- `UNSUPPORTED_MEDIA_TYPE`：请求为图片或图片语义
- `NO_AVAILABLE_TOOL`：可用工具不足
- `TOOL_REGISTRY_MISSING`：工具无 node 映射
- `INTERNAL_ERROR`：服务内部异常

## 9. 通讯约定（软件侧）

- 协议：HTTP/JSON
- 鉴权：`Authorization: Bearer <API_TOKEN>`
- 超时建议：
  - 首次请求（模型冷启动）可设置 60~120 秒
  - 常态请求可设置 10~30 秒
- 重试策略：
  - 连接重置/超时建议指数退避重试 1~2 次

## 10. 上线前验收清单

- `docker compose --profile llm ps` 两个服务均 `Up`
- `/healthz` 返回 200
- `/v1/models` 返回 200，模型名为 `qwen2.5-3b-instruct`
- `/plan_engine_nodes` 返回 `ok=true` 且 `nodes` 非空
- `nvidia-smi` 中 vLLM 进程显存符合预期（默认约 5–7GB）
- 软件侧能正确消费 `node_type + node_config`

## 11. 已知限制

- 当前为“仅视频”服务，不处理图片请求
- `nodes` 为处理节点数组，不自动拼装 Decoder/Encoder
- 复杂节点覆盖还在持续扩展，建议软件侧对未知节点做兜底

## 12. 项目结构与文件说明（当前版本）

```text
.
├── .dockerignore              # Docker 构建上下文忽略规则
├── .env                       # 本机运行配置（本地私有，不建议提交）
├── .env.example               # 环境变量模板
├── .gitignore                 # Git 忽略规则
├── Dockerfile                 # sr-llm-planner 业务镜像构建文件
├── README.md                  # 主交付文档（当前文件）
├── docker-compose.yml         # 编排 sr-llm-planner 与 vllm sidecar
├── pytest.ini                 # pytest 测试发现与配置
├── requirements.txt           # Python 依赖清单
├── app/
│   ├── __init__.py            # Python 包标记文件
│   ├── config.py              # 环境变量读取与 Settings 配置模型
│   ├── main.py                # FastAPI 入口、生命周期、请求日志
│   ├── security.py            # Bearer Token 鉴权
│   ├── schemas.py             # 请求/响应与业务模型（Pydantic）
│   ├── validators.py          # plan 合法性校验与 PlannerError
│   ├── prompt_builder.py      # LLM 提示词构造（严格 JSON）
│   ├── llm_client.py          # OpenAI-compatible 客户端（超时/网络/响应错误归一化）
│   ├── json_repair.py         # LLM 输出 JSON 解析与修复
│   ├── fallback.py            # 规则兜底规划器（关键词识别/工具选择/参数生成）
│   ├── planner.py             # 统一规划入口（LLM 优先 + 失败回退 + 错误包装）
│   ├── tool_registry.py       # tool -> engine 节点类型/默认参数映射（含别名）
│   ├── engine_adapter.py      # plan.pipeline -> nodes 转换适配层
│   └── api/
│       ├── __init__.py        # API 子包标记文件
│       └── routes.py          # HTTP 路由：/healthz /plan_pipeline /plan_engine_nodes
└── tests/
    └── test_api.py            # API 回归测试（健康检查、规划成功/失败、LLM回退、nodes、鉴权、仅视频）
```

