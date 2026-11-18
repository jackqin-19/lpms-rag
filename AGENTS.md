# 项目开发约定

本项目是核电一回路关键设备的专业知识库与RAG模块，覆盖松脱部件、主泵/旋转机械、关键阀门和其他关键设备。先读 `docs/README.md`，再读相关需求、当前架构和目标设计。本文适用于仓库及子目录。

## 事实与范围

- `docs/ARCHITECTURE.md`描述当前0.3实现：Django5.2＋DRF、PostgreSQL、React19.2.5＋Vite8.0.10＋Ant Design6.3.7；目标架构中尚未落地的部分仍为待办。不得把目标设计写成已实现能力。
- 合同需求以 `docs/REQUIREMENTS.md` 中登记的原始技术要求为依据；原项目介绍是业务背景，不证明当前模型、接口或准确率。
- RAG负责专业资料与证据接入，不代替信号计算、故障真值确认或整个项目的模型训练交付。
- 模型输出不能自动转成知识依据。工程结论必须能追溯到明确版本的原文；未知适用条件保持未知。

## 代码边界

- `frontend`负责界面；`backend`负责Django/DRF、持久化模型与后台任务；`rag_system`内的`documents/storage/retrieval/models/services`分别负责解析、仓储、检索、推理适配与编排。HTTP边界在`backend/knowledge/views.py`，不再维护旧FastAPI接口。
- 正常运行只用PostgreSQL。`legacy_sqlite.py`仅供显式迁移和临时核心测试；不能悄悄把生产服务切回SQLite。
- 保留原问题独立检索通路。预测只能作为可标识的补充线索，不作故障事实或权限依据。
- 回答模型与embedding配置分离。更换回答模型不应重建资料向量；更换embedding权重必须改变索引版本并重新编码。
- 发布、撤回和入库由明确业务操作触发。启动和测试不得自动导入历史语料。
- 不在没有真实接口资料时编造设备映射、模型服务地址或多模态输入格式。

## 资料与保密

- 采购方原件、知识库、数据库、权重、密钥、完整提示词和敏感运行日志不提交Git；私有仓库也不能代替资料使用授权。
- 测试使用临时目录和明确的模拟内容，不向默认知识库写测试资料，不混入未知样本真实标签。
- 原件只读留存，版本与处理结果独立关联。撤回停止检索，物理删除应有独立明确的用户指令。
- 日志默认记录标识、状态和耗时，不记录完整专业原文、信号数组、密钥或完整回答。

## 验证与交付

- 功能变化运行相关回归；必要时运行 `D:\RAGRuntime\venv\Scripts\python.exe -B -m unittest discover -s tests -v`。
- PostgreSQL/DRF验证使用独立`test_zhiju`：`D:\RAGRuntime\venv\Scripts\python.exe -B backend/manage.py test backend.knowledge --keepdb --noinput`。前端运行`npm run lint`和`npm run build`，并检查真实页面。不得将测试数据库设置为正式`zhiju`。
- 修改检索或生成策略时，使用`docs/EVALUATION_WORKFLOW.md`中的固定集记录修改前后对照；资料或本地模型缺失时如实记录未运行，不自动下载或入库。自动检查通过后仍复查限定词、重复项和引用归属，不把开发集当作独立专业效果评测。
- 只改文档时检查链接、模板、状态及 `git diff --check`，不反复加载模型。
- 知识库只读检查：`D:\RAGRuntime\venv\Scripts\python.exe -B scripts/audit_collection.py`。空库不应被检查过程创建或填充。
- 不以软件测试、引用编号存在或生成流畅度代替专业效果评测。效果、容量、权限和恢复能力需各自提供验证记录。
- 修改公开接口、存储格式或资料状态时同步需求映射、接口说明与迁移影响；涉及目标能力时同步工作包状态。
