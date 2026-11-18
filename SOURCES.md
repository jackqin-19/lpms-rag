# 组件来源与核对记录

2026-11-18 按用户要求清空本地知识库。公开原始资料、官方发布页、原件哈希与题录保留在 `knowledge_sources`，仅供重新筛选。原有知识片段、向量、数据库及数据库备份均已删除，当前没有已入库资料；此前字数与测试结果只作为历史处理记录。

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

历史示例来源：早期三份流程示例均为手写演示文本，未作为正式文献、核电阈值、专家意见或真实案例使用。当前公开参考资料与采购方正式项目资料的范围见 `knowledge_sources/README.md`。
