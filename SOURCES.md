# 组件来源与核对记录

2026-11-18先按用户要求清空了旧知识库，之后按明确指令导入两份真实公开专利供本机试用，范围见[试用说明](docs/PUBLIC_TRIAL.md)。仓库不附带专业原件和知识正文；当前资料获取状态见 [资料台账](docs/registers/source_register.csv)，不把历史批次字数或测试结果当作当前成果。

核对日期：2026-11-17。技术能力和许可参考下列官方来源；发布项目时应按实际使用版本附带许可证及要求的声明。

| 组件 | 官方来源 | 核对事项 |
|---|---|---|
| Ollama 0.40.16 Windows standalone | https://github.com/ollama/ollama/releases/tag/v0.40.16 | Windows amd64 ZIP；主程序数字签名有效，签发对象 Ollama Inc.；Ollama 主项目 MIT，第三方运行库各自许可随 ZIP 附带 |
| Windows GPU 支持 | https://docs.ollama.com/windows | 本机 RTX 5060 / 616.92 驱动，实际 GPU 运行另记实测 |
| Qwen3-8B | https://ollama.com/library/qwen3:8b | 8.19B、Q4_K_M、约5.2GB；以拉取 manifest / 实际 show 结果为准 |
| Qwen 原始模型 | https://huggingface.co/Qwen/Qwen3-8B | Apache-2.0；Ollama 量化包仍需遵循模型许可 |
| BGE-M3 | https://ollama.com/library/bge-m3 | 约1.2GB，本 Demo 强制 CPU 编码 |
| BGE 官方模型 | https://huggingface.co/BAAI/bge-m3 | MIT；本 Demo 仅使用稠密向量 |
| Embedding 接口 | https://docs.ollama.com/api/embed | input、truncate、options、keep_alive；生成向量不等同于微调 |
| OpenAI 兼容接口 | https://docs.ollama.com/api/openai-compatibility | 本地 /v1/chat/completions；使用 Modelfile 设置上下文 |
| 思考开关 | https://docs.ollama.com/capabilities/thinking | Qwen3 可关闭思考；兼容 API 使用 reasoning_effort:none |
| 上下文与显存 | https://docs.ollama.com/context-length | 上下文越长，缓存显存需求越高；本次设4096 |
| FastAPI | https://github.com/fastapi/fastapi | MIT |
| Uvicorn | https://github.com/encode/uvicorn | BSD-3-Clause |
| pypdf | https://github.com/py-pdf/pypdf | BSD-3-Clause；不提供 OCR |
| python-docx | https://github.com/python-openxml/python-docx | MIT |
| CPython | https://docs.python.org/3.12/license.html | PSF 许可；3.12.14 从本机已提供的独立运行时复制，许可随运行时保留 |

历史示例来源：早期三份流程示例均为手写演示文本，未作为正式文献、核电阈值、专家意见或真实案例使用。公开参考资料与采购方正式资料的范围见 [知识治理规范](docs/KNOWLEDGE_GOVERNANCE.md)。

## 企业级目标的技术参考

以下仅核对官方能力说明，组件尚未因文档整理而部署。正式引入前冻结版本、代码与模型权重许可、第三方依赖、离线包及完整性清单；不以开源项目名称代替许可核对。

| 候选/目标 | 官方来源 | 本次设计使用的依据与待验证项 |
|---|---|---|
| PostgreSQL全文检索 | https://www.postgresql.org/docs/current/textsearch-controls.html | 词项、查询和排序能力；中文词项处理需应用侧设计，FTS排序不等于BM25 |
| pgvector | https://github.com/pgvector/pgvector | 可与全文检索组合；目标评测过滤下召回、精确/近似索引、资源及版本兼容 |
| Docling | https://docling-project.github.io/docling/concepts/docling_document/ | 文档层级、表格、图片和出处模型；需验证中文资料及OCR依赖，尚未部署 |
| OWASP提示注入参考 | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | 文档可含间接指令，RAG或微调不能单独消除风险；权限应由服务端独立执行 |

企业级目标细节见 [目标架构](docs/ENTERPRISE_ARCHITECTURE.md)。这些来源不计入LPMS实体知识正文。
