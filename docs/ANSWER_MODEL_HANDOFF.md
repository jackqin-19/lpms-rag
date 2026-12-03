# 模型组接入指南

先测试回答模型的文本接口。这个步骤只需要本仓库、Python 3.12 和可访问的模型服务。在有仓库读取权限的账号下克隆代码，以下 PowerShell 命令从仓库根目录执行。

## 1. 向模型服务提供方确认四件事

| 项目 | 填写内容 |
| --- | --- |
| 接口与模型 ID | 从运行 RAG 的电脑可访问的基础地址，以及服务端接受的精确模型名。适配器会在基础地址末尾追加 `/chat/completions`。服务路径为 `/v1/chat/completions` 时，基础地址填到 `/v1`。 |
| 鉴权 | 若需 Bearer 鉴权，在运行检查脚本的进程环境中注入密钥。`api_key_env` 填环境变量名。独立检查脚本只读取进程环境；Django 运行时也支持项目的本地 `.env`。 |
| 上下文与输出上限 | 提供当前部署实际可用的上下文长度与单次最大输出 token 数，用于配置 `context_window`、`max_tokens` 和 `repair_max_tokens`。 |
| 流式与超时 | 确认是否支持 SSE、首次加载通常耗时多久。普通请求必须支持 `stream: false`。 |

推理请求使用普通文本消息、模型 ID、temperature 和 max_tokens。普通响应从 `choices[0].message.content` 取回答正文。启用流式时从 SSE 的 `choices[].delta.content` 取增量，结束时需要 `finish_reason`。服务若只支持非流式，先设 `streaming: false`。仅提供权重时，需要模型团队先用自己的推理环境把权重部署成上述接口。

## 2. 用独立配置验证

```powershell
New-Item -ItemType Directory -Force output | Out-Null
Copy-Item config.json output/model.local.json
```

首次复制后编辑 `output/model.local.json` 中的 `llm` 节。填入上表信息，清空默认模型专用的 `extra_body` 和 `repair_extra_body`（都设为 `{}`），显式填写 `streaming`。只有模型服务明确需要时才加入其专用选项。`request_timeout` 的单位为秒。保留其余配置节，检查脚本只调用回答模型。后续复测直接使用已编辑的配置。

```powershell
$report = "output/answer-model-$(Get-Date -Format yyyyMMdd-HHmmss).json"
python -B scripts/check_answer_model.py --config output/model.local.json --output $report
```

检查会把一条虚构的“17 天”记录发给配置的模型，不需要 PostgreSQL、前端、embedding 或项目文献。退出码 0 表示启用的检查通过。报告中的各项含义如下。

| 检查 | 核对什么 |
| --- | --- |
| plain_chat | 普通请求能取得非空正文。失败时优先核对地址、模型 ID、鉴权及参数。 |
| evidence_citation | 模型能根据给定片段回答，保留数值 17 和引用 [E1]。 |
| sse_output | 服务发出可读增量并正常结束。 |
| cancel_before_request / cancel_during_stream | 客户端能在发送前或收到增量后取消读取。GPU 是否及时释放需在推理端观察。 |

关闭流式后，流式输出和流中取消显示 `not_requested`。失败项的 `reason` 标记排查方向，例如 `connection_failed`（地址或服务连通性）、`http_401`（鉴权）或 `unexpected_result`（结果未满足样例要求）。交接时回传模型版本、仓库提交号、是否启用流式和这份检查报告。报告省略密钥、提示词和回答正文。

## 3. 接入工作台并核对一次原文

在已部署的工作台，将验证过的 `llm` 节应用到运行目录的 `config.json`，给服务进程配置相同的鉴权环境，重启应用。沿用原有 embedding 和索引。先关闭「查知识库」发一句普通问题，确认模型有回复；再打开开关，用一份已发布的资料提问。核对本轮实际生成模式、答案中的数字与限定词，点开引用核对原文和位置。若本轮返回原文摘录，应单独记录为回退。

**在另一台机器搭完整工作台**，先准备可连接的 PostgreSQL 数据库、独立的 Django 密钥、Python 3.12 环境、支持项目 Vite 版本的 Node.js 和现有 embedding 服务（当前适配 Ollama 的 `/api/embed`）。复制 `.env.example` 为本地 `.env` 并填好数据库连接及密钥，配置好两个模型服务后，在已激活的 Python 环境中执行：

```powershell
python -m pip install -r requirements.txt
python backend/manage.py migrate
npm --prefix frontend ci
npm --prefix frontend run build
```

从根目录开两个终端，分别运行 `python app.py` 和 `python backend/manage.py rag_worker`，用浏览器打开 `http://127.0.0.1:8765/`。首次联调可在专用测试库导入自行编写的模拟 TXT，核对、发布并等待索引就绪。新克隆不含开发机的文献、数据库或模型权重。仓库根目录的 Windows 双击启动器面向已装好配套运行环境的开发机。

目标模型的专业效果须用真实模型和获准使用的资料复测。多模态监测输入属于后续独立联调。详见[接口协议](INTEGRATION.md)和[固定问题评测](EVALUATION_WORKFLOW.md)。
