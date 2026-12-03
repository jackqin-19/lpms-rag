# 知据 · 一回路设备知识平台

**自研回答模型接入入口** · 模型组可先用 Python 和合成样例测试自己的推理服务，再接本地知识库。见[模型组接入指南](docs/ANSWER_MODEL_HANDOFF.md)。

本地专业资料与RAG工作区，面向核电一回路松脱部件、主泵/旋转机械、关键阀门及其他关键设备。资料以公开中英文文献、专利说明书、公开设计文件/报告和获准使用的出版著作为主。

问答页用“查知识库”开关决定是否检索：开启先查原文再生成回答，关闭直接与本地模型交流；“仅检索原文”保留为辅助操作。回答模型只需兼容文本对话接口，不要求工具调用支持，更换回答模型不需重建资料向量。

**当前0.4沿用Django5.2＋DRF、真实PostgreSQL与React前端。** 新增持久多轮会话、真实流式与停止、Markdown回答、引用侧栏和检索测试；前端重构为日常工作区。按用户范围，本轮不扩展OCR、资料治理和生产部署能力。使用、更新及验证边界见[0.4交付说明](docs/WORKSPACE_04.md)，实际监测接口、自研模型和正式验收仍需联调。

## 本机使用

双击`启动RAG.cmd`，打开 **http://127.0.0.1:8765/**。`停止RAG.cmd`仅停止该启动器记录且进程指纹匹配的服务。代码在桌面RAG目录，Python、PostgreSQL和模型在`D:\RAGRuntime`。

1. **文献资源**：导入PDF、DOCX、TXT或MD，登记专业方向、语言、公开号/版本及来源。
2. **处理任务**：后台整理正文与知识单元；结果先进入待核对区。失败保留原因，现有发布资料不受替换。
3. **资料详情**：对照原件核对正文、页码、使用条件后发布。之后点击“更新索引”。
4. **专业问答**：输入问题，可按设备方向筛选，也可关闭生成只看原文。点击回答旁的[E1]定位对应证据，继续查看该版本原件。

当前可检索26份公开参考资料：23份中文专利说明书、3篇CC BY 4.0英文论文，覆盖松脱部件、主泵/旋转机械、关键阀门和其他一回路关键设备；1,583个单元均已编码。中文正文按句去重统计102,028个基本汉字，合格验收登记仍为0；另有2份英文报告保留草稿。参考资料可用于检索与出处核对，不能将其数量直接当作项目适用性或合同验收结论。详见[本轮入库记录](docs/PUBLIC_COLLECTION_20261118.md)与[资料建设计划](docs/OPEN_LITERATURE_PLAN.md)。

## 固定技术组合

| 层 | 当前版本与职责 |
|---|---|
| HTTP后端 | Django5.2.19＋DRF3.18.3，参数校验、原件/版本、任务、问答与导出 |
| 数据库 | PostgreSQL17.12，保存资料、正文、向量、任务和操作记录 |
| 前端 | React19.2.5＋Vite8.0.10＋Ant Design6.3.7，按页面拆分并按需加载 |
| 解析 | pypdf、python-docx；扫描件先OCR，尚未内置OCR和复杂图文结构化 |
| 检索 | 应用侧BM25＋BGE-M3稠密向量，RRF融合；向量JSONB存储，应用精确余弦排序 |
| 本地模型 | Ollama：CPU BGE-M3与量化Qwen3-8B分别配置；embedding不微调 |

PostgreSQL已部署，**pgvector近似索引尚未部署**。十万字不是容量压测指标；扩量后按真实片段数量与查询延迟验证是否启用pgvector。

## 目录与边界

```text
backend/
  config/                     Django配置、路由与ASGI
  knowledge/
    models.py                 资料、版本、单元、任务与审计模型
    migrations/               可复用数据库迁移
    views.py                  DRF接口
    management/commands/      后台worker与显式旧库迁移
    tests.py                  隔离PostgreSQL接口测试
frontend/src/
  app/Workspace.jsx           工作区状态与操作编排
  pages/                     概览、问答、文献、任务、连接
  components/                公共原生SVG与展示组件
  lib/                       请求与资料分类
rag_system/
  documents/                 解析、编号段落、分段与原文定位
  storage/                   PostgreSQL仓储；显式旧库迁移/测试适配器
  retrieval/                 原问题、背景、预测分路召回与证据组装
  models/                    embedding与回答模型适配器
  services/                  知识生命周期与问答编排
scripts/                     审计、评测与模型检查
docs/                        需求、协议、治理、资料计划、验证和部署说明
app.py / launcher.py         本机服务启动与停止
```

旧FastAPI路由、静态`web`前端、根目录兼容导入文件和过期泛资料收集脚本已移除。原件、历史版本、开发回归集和必要迁移适配器保留。

## 自研模型接入

`config.json`中的`llm`和`embedding`独立。自研文本模型兼容OpenAI `/v1/chat/completions`时，调整`llm.base_url`、`model`、`context_window`、`request_timeout`及必要`extra_body`，重启后重跑固定问题。密钥只配置环境变量名。更换回答模型不重建文献向量；更换embedding权重必须改索引版本并重新编码。

真实多模态输入和通道/测点映射仍需单独联调；界面手工填写的监测背景只是协议验证入口。8GB显存不保证自研10B能够全部放入显存。生成默认60秒等待上限，服务失败时返回原文；满载时可先用“仅检索原文”。

## 验证与交接

```powershell
& 'D:\RAGRuntime\venv\Scripts\python.exe' -B -m unittest discover -s tests -q
& 'D:\RAGRuntime\venv\Scripts\python.exe' -B backend/manage.py test backend.knowledge --keepdb --noinput
& 'D:\RAGRuntime\venv\Scripts\python.exe' -B scripts/audit_collection.py
cd frontend
npm ci
npm run lint
npm run build
```

前端构建产物由Django提供；仓库不提交`node_modules/dist`、数据库、专业原件、模型和密钥。指定Vite8.0.10的开发依赖审计存在告警，已禁用项目`dev`快捷启动，未启动开发服务器；这不能代替依赖修复。版本升级与项目统一要求协调，见[组件来源](SOURCES.md)和[部署说明](docs/DEPLOYMENT_OPERATIONS.md)。

- [项目文档总览](docs/README.md)
- [当前架构](docs/ARCHITECTURE.md) · [接口协议](docs/INTEGRATION.md)
- [本次迁移与验证](docs/STACK_MIGRATION.md) · [固定问题评测](docs/EVALUATION_WORKFLOW.md)
- 私有仓库：[jackqin-19/lpms-rag](https://github.com/jackqin-19/lpms-rag)

公开可访问不自动等于可再分发或适用于本机组。专业原文、模型输出和验收状态分别保留；自动检查通过不代表专家确认或专业正确率。
