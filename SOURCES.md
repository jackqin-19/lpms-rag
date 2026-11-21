# 组件来源与核对记录

2026-11-18先按用户要求清空了旧知识库，之后按明确指令导入两份真实公开专利供本机试用，范围见[试用说明](docs/PUBLIC_TRIAL.md)。仓库不附带专业原件和知识正文；当前资料获取状态见 [资料台账](docs/registers/source_register.csv)，不把历史批次字数或测试结果当作当前成果。

核对日期：2026-11-18。技术能力和许可参考下列官方来源；发布项目时应按实际使用版本附带许可证及要求的声明。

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
| Django5.2.19 / DRF3.18.3 | https://docs.djangoproject.com/en/5.2/releases/5.2/ · https://www.django-rest-framework.org/ | 已安装与运行；BSD系列许可证，具体声明随版本包归档 |
| PostgreSQL17.12 Windows binaries | https://www.postgresql.org/download/windows/ · https://www.enterprisedb.com/download-postgresql-binaries | 官方入口取得便携二进制；PostgreSQL License及二进制附带第三方许可 |
| psycopg3.3.9 | https://www.psycopg.org/psycopg3/docs/ | Python/PostgreSQL驱动；LGPL-3.0及binary包依赖许可需随部署归档 |
| WhiteNoise6.12.0 | https://whitenoise.readthedocs.io/ | MIT；当前提供已构建React静态文件 |
| React19.2.5 | https://www.npmjs.com/package/react/v/19.2.5 | MIT；实际npm注册表及package-lock固定版本 |
| Vite8.0.10 | https://www.npmjs.com/package/vite/v/8.0.10 | MIT；按用户指定版本保留，开发工具审计告警见下文 |
| Ant Design6.3.7 | https://www.npmjs.com/package/antd/v/6.3.7 | MIT；实际npm注册表及package-lock固定版本 |
| react-markdown10.1.0 | https://github.com/remarkjs/react-markdown | MIT；React原生Markdown展示，未引入执行原始HTML的插件，skipHtml开启 |
| remark-gfm4.0.1 | https://github.com/remarkjs/remark-gfm | MIT；表格/列表等GFM解析，实际版本锁在package-lock |
| Django异步StreamingHttpResponse | https://docs.djangoproject.com/en/5.2/ref/request-response/#django.http.StreamingHttpResponse | ASGI下使用异步迭代器发送真实SSE，后台推理与页面连接分开；不是WSGI伪流式 |
| Uvicorn | https://github.com/encode/uvicorn | BSD-3-Clause |
| pypdf | https://github.com/py-pdf/pypdf | BSD-3-Clause；不提供 OCR |
| fontTools4.68.0 | https://pypi.org/project/fonttools/4.68.0/ · https://github.com/fonttools/fonttools | MIT；补齐PDF字体映射依赖，实际版本锁定；不等于公式或符号已专业审定 |
| python-docx | https://github.com/python-openxml/python-docx | MIT |
| CPython | https://docs.python.org/3.12/license.html | PSF 许可；3.12.14 从本机已提供的独立运行时复制，许可随运行时保留 |

历史示例来源：早期三份流程示例均为手写演示文本，未作为正式文献、核电阈值、专家意见或真实案例使用。公开参考资料与采购方正式资料的范围见 [知识治理规范](docs/KNOWLEDGE_GOVERNANCE.md)。

## 企业级目标的技术参考

PostgreSQL已经部署；下表中pgvector、Docling/OCR等仍仅核对官方能力，尚未部署。正式引入前冻结版本、代码与模型权重许可、第三方依赖、离线包及完整性清单；不以开源项目名称代替许可核对。

| 候选/目标 | 官方来源 | 本次设计使用的依据与待验证项 |
|---|---|---|
| PostgreSQL全文检索 | https://www.postgresql.org/docs/current/textsearch-controls.html | 词项、查询和排序能力；中文词项处理需应用侧设计，FTS排序不等于BM25 |
| pgvector | https://github.com/pgvector/pgvector | 可与全文检索组合；目标评测过滤下召回、精确/近似索引、资源及版本兼容 |
| Docling | https://docling-project.github.io/docling/concepts/docling_document/ | 文档层级、表格、图片和出处模型；需验证中文资料及OCR依赖，尚未部署 |
| OWASP提示注入参考 | https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | 文档可含间接指令，RAG或微调不能单独消除风险；权限应由服务端独立执行 |

企业级目标细节见 [目标架构](docs/ENTERPRISE_ARCHITECTURE.md)。这些来源不计入LPMS实体知识正文。

## 0.3依赖与资料状态补充

2026-11-21原页对照使用本机已安装Poppler 26.07.0的pdftoppm（Codex本机运行环境所带工具），官方项目入口：https://poppler.freedesktop.org/ 。本仓库只保存调用代码，不分发其二进制。项目离线打包时应核对实际工具及随附许可证；缺少工具仅影响页图预览，不影响留存原件打开。RAG_PDFTOPPM配置及实际渲染验证见docs/DOCUMENT_CLARITY_20261121.md。

Python直依赖见requirements.txt，安装环境快照见requirements-lock.txt；前端完整依赖见frontend/package-lock.json。Prettier与ESLint仅用于开发检查，不是服务端运行组件。许可证汇总不是完整法律意见，离线包仍需保留所有实际依赖与二进制附带声明。

本轮完整npm audit报告4项高风险开发依赖归属（Vite及传递依赖）；audit --omit=dev运行依赖告警0。Vite8.0.10按指定版本保留，项目禁用dev快捷入口且由Django提供build产物；这不等于漏洞修复。已将版本协调作为部署限制记录。官方安全入口：https://github.com/vitejs/vite/security 。

新增两份英文公开原件来自DOE OSTI，仅形成待核对草稿；IAEA NP-T-1.2版权条件未满足，不收录全文。相关原始链接、适用限制与真实状态见[公开资料计划](docs/OPEN_LITERATURE_PLAN.md)。

0.4新增Markdown运行依赖后，2026-11-19执行npm audit --omit=dev，报告0项运行依赖告警；不改变上述指定Vite开发依赖的版本与已知限制。Markdown不执行HTML，也不自动加载模型输出的远程图片。全部实际版本锁在package-lock，正式离线分发仍需保留实际包的许可证。

2026-11-21中文资料补充：[上海交通大学学报2022综述原HTML](https://xuebao.sjtu.edu.cn/article/2022/1006-2467/1006-2467-56-3-267.shtml)；[期刊CC BY 4.0政策](https://xuebao.sjtu.edu.cn/CN/column/column2026.shtml)。21段原文选取、作者署名、处理改动、原件及政策指纹均留存，见[本轮台账](docs/registers/public_batch_20261121.csv)和[实际范围](docs/RESOURCE_CONTEXT_20261121.md)。未以题录或许可政策正文计入十万字。
