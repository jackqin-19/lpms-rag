# 监测系统与模型接入约定

下列示例全部是模拟接口数据，不代表真实设备、模型预测或工程结论。

本文只列当前0.2协议。企业级目标中的身份/项目上下文、后台任务和发布快照尚未加入当前REST参数；`contracts.py`会拒绝未知字段。未来扩展见 [企业级目标架构](ENTERPRISE_ARCHITECTURE.md)，不得把目标模板直接当作当前请求。

## 问答输入

`POST /api/retrieve`只检索，即使传入`generate:true`也不调用回答模型。

`POST /api/ask`使用同一输入；`generate:false`仅返回原文，`true`尝试本地模型生成，失败时回退原文。

```json
{
  "question": "当前报警需要核对哪些资料？",
  "known_conditions": {"equipment": "", "condition": ""},
  "business_context": {
    "file_id": "模拟文件标识",
    "channel_id": "模拟通道",
    "measurement_point": "模拟测点",
    "source": "监测界面"
  },
  "signal_facts": {
    "source": "模拟信号分析模块",
    "features": [{"name": "峰值", "value": 1.2, "unit": "V", "source": "模拟计算器"}],
    "predictions": [{"label": "撞击", "confidence": 0.6, "source": "模拟分类器"}]
  },
  "generate": false
}
```

各背景对象都可省略。`known_conditions`支持equipment/condition；`business_context`和`signal_facts`也可提供这两个字段，但重复提供必须一致，否则400报错。file_id、channel_id、measurement_point重复提供时同样检查一致性。

信号结果只接受协议定义的结构化字段：source、file_id、channel_id、measurement_point、equipment、condition、features、predictions、self_test_status。拒绝原始waveform、true_label和其他未知字段。特征、预测、自检结果必须注明总体source；预测还需注明其自身source，confidence可省略，不可用它冒充诊断置信度。

业务含义：

| 字段 | 对检索的影响 |
|---|---|
| question | 原问题独立召回，始终保留 |
| equipment / condition | 过滤明确不匹配的资料，未知候选明确提示 |
| measurement_point | 测点名称补充查询，不推断测点设备映射 |
| features[].name | 特征名称补充查询 |
| features[].value / unit | 保留计算结果供回答使用，不直接拼成查询 |
| predictions[].label | 低权重补充召回，保留原问题通路，不作硬过滤 |
| file_id / channel_id | 标识当前观察对象，不假设其出现在文档中 |

返回answer、mode、evidence、warnings、notices、retrieval_context、validation、stats及model。每份evidence包含独立版本标识、来源指纹、定位、原文、资料性质、适用性状态和命中通路。`validation.reference_ids`只表示引用编号检查；`claim_support`仍为`not_automatically_verified`。

`notices`为兼容性新增数组，每项含`code`、`message`、`display`；display为warning（醒目）、note（简洁提示）或detail（可折叠说明）。例如applicability_unknown为note、reference_ids_checked/context_reduced为detail、incomplete_evidence/generation_fallback为warning。旧warnings数组保持全部文字，原有客户端不必立即修改。stats新增repeated_passages_skipped和focused_category_lookup，分别说明同版重复剔除及狭义类别查找规则是否启用，不表示专业正确率。

后续兼容新增：`stats.focused_condition_lookup`和`focused_inclusion_lookup`表示单段报警分支/包含清单规则是否使用；`requested_document_ids`与`missing_document_ids`记录问题中明确的CN专利编号及当前检索范围缺失项。`requested_document_missing`为醒目notice。全部缺失时mode为“缺少证据”，不调用回答模型；部分指定文献缺失时返回已有原文，mode为“原文摘录”，不生成完整比较答案。未写编号的普通问答维持原流程；其他编号类型尚未支持此约束。

第三轮为兼容新增返回字段，**不是可直接提交的请求参数**：

- `stats.requested_source_locators`为公开号→段号列表；`missing_source_locators`与`uncovered_source_locators`为`{document, clause}`数组，分别表示发布库缺段、已有段但预算/检索未完整覆盖。`uncovered_document_ids`表示指定资料未取回。
- `stats.ambiguous_source_locators`记录只给段号未给公开号的请求；此时说明来源不明，不跨文献猜测。`heading_fragments_skipped`为普通查询抑制的短标题数量。
- `evidence.selection_required`为请求范围内应一起保留的依据标记；不是专家认定或证据可信度。预算不能容纳全部必需证据时，不再减少其中一份后生成完整结论，而回退原文。
- `requested_locator_missing`、`ambiguous_source_locator`、`required_evidence_uncovered`、`required_context_fallback`均为醒目notice。部分缺段/覆盖不足为原文摘录；全部无法取回为缺少证据。现有输入字段和模型接口不变。

例：`CN107544337B说明书[0047]`定位到当前已发布的该段及其第5、6页；`CN107544337B第22至24段`按段号范围处理。多资料请尽量在每个编号后写清段号；简单并列资料共用末尾段号也支持。范围逆序或超过32段返回400，提示缩小范围。段落列表来自已登记知识单元，不保证未纳入的原PDF部分已被索引。

编号说明书的unit_metadata可含pdf_pages、source_spans和source_incomplete。source_spans的start/end为当前content中的Python字符偏移（end不包含），content_sha256对应这个范围的UTF-8文本；父段补回时同步调整偏移。clause_incomplete同时反映未补齐父段和来源边界不完整。完整页号保存在pdf_pages，pdf_page保留首个页号兼容旧客户端。

## 资料生命周期

- `POST /api/ingest`：文件base64、filename、version及可选metadata。metadata包含source_kind、source_url、publisher、applicability_status、scope、usage_note。默认待核对。
- `POST /api/publish`：document_id、reviewed:true。存在解析提示时另需acknowledge_warnings:true；count_as_qualified:true还需review_note。流程示例和简短通报不允许计为合格正文。
- `POST /api/withdraw`：document_id及reason。停止该版本检索，不删除历史。
- `GET /api/document/{id}/history`：版本列表和该版本操作记录。
- `GET /api/document/{id}/export?format=json|md`：规范单元导出。
- `GET /api/original/{id}`：精确取得该版本原件。
- `POST /api/reindex`：只编码当前已发布版本。

source_kind枚举：project_document、standard、research、case_report、public_notice、reference、example。applicability_status默认为unknown，可记录reference_only或confirmed；confirmed是调用方提供的记录，不是系统自动审定。

## 自研模型

资料处理和检索不引用具体回答模型权重。模型适配器位于`rag_system/models/client.py`，当前分别实现Ollama embedding与OpenAI兼容文本回答。

若自研文本服务兼容`POST /v1/chat/completions`，在config.json修改llm的base_url、model、context_window及必要extra_body；鉴权只填写api_key_env环境变量名，不写入密钥。当前接口使用非流式messages，读取choices[0].message.content。不同tokenizer与服务端截断行为需联调验证。

多模态输入及模型内部的信号编码不是本次已实现能力，后续应在独立适配器承接；原问题、检索证据和信号结果的业务分工保持一致。

## 部署边界

仅监听本机，未实现生产级身份认证和多人审批。模型离线、上下文超限、引用编号不合法时返回原文摘录及warnings。RAG_DATABASE环境变量可指定独立的测试数据库；测试不应使用默认data/knowledge.db。

真实资料的上下文预算修复：同一来源的版本/范围/适用性信息在模型输入中仅保留一次；超限时依次移除末尾证据单元并在warnings/notices提示，不在生成阶段裁断原文或丢弃业务条件。保留单元是否覆盖完整父段另看clause_incomplete；若一份证据仍放不下，回退原文。stats分别报告retrieved_evidence_count与generation_evidence_count。
