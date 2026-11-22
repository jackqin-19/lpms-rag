# 监测系统与模型接入约定

下列示例全部是模拟接口数据，不代表真实设备、模型预测或工程结论。

本文列当前0.4协议（保留0.3已有接口）。DRF使用同源CSRF与仅本机访问约束；写请求先GET `/api/bootstrap`，保留会话Cookie并把返回token放入`X-CSRFToken`。这不是生产身份认证。企业级身份/项目权限、发布快照尚未实现，未定义请求字段仍拒绝。未来扩展见 [企业级目标架构](ENTERPRISE_ARCHITECTURE.md)，不得把目标模板直接当作当前请求。

## 问答输入

`POST /api/retrieve`只检索，即使传入`generate:true`也不调用回答模型。

`POST /api/ask`使用同一输入；`generate:false`仅返回原文，`true`时由`use_knowledge`开关控制是否检索。

2026-11-19：用户明确选择“查知识库”，不使用模型工具调用、前置分类或任务拆分，不增加算术工具。

| 请求 | 实际行为 |
|---|---|
| `generate:true, use_knowledge:false` | 只请求本地模型，不查询知识库、不调用embedding |
| `generate:true, use_knowledge:true` | 先检索原问题，再请求模型结合证据生成回答 |
| `generate:false`或`/api/retrieve` | 只检索原文；即使`use_knowledge:false`也检索，不调用回答模型 |

`use_knowledge`为新增布尔字段，默认`true`。旧调用方省略时现在会明确先检索，不再由模型决定；要普通对话必须传`false`。界面默认开启，切换仅影响后续提问，历史回答上的检索状态依据实际执行结果显示。

`response_kind:assistant`为模型回答，`knowledge`为仅检索。`stats.retrieval_skipped`表示本次是否实际执行检索，并不表示预测的任务类别。未检索时无证据或工程核查提示；检索后提供真实证据、位置和资料缺口，再由模型回答。普通内容无需引用，原文支持的专业结论应引用实际[E]编号；引用编号校验不保证逐条结论受原文支持。

服务始终保留当前用户原问题独立检索，不使用模型改写替代原查询。两种生成模式均只发送普通system/user文本消息，不发送工具定义，不执行模型返回的工具请求；自研模型不必支持tool_calls。旧`llm.supports_tools`配置不再参与决策。只需兼容文本chat/completions；embedding与索引独立，不需重新编码。此次无数据库结构或存储格式迁移。

```json
{
  "question": "当前报警需要核对哪些资料？",
  "knowledge_filters": {"domain": "loose_parts", "language": "zh"},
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
  "generate": true,
  "use_knowledge": true
}
```

`knowledge_filters`可省略，domain为loose_parts/rotating/valves/other_primary或空串，language为zh/en/bilingual或空串。分类筛选不证明设备工况适用，未登记分类不会被具体分类筛选视作匹配。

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

后续兼容新增：`stats.focused_condition_lookup`和`focused_inclusion_lookup`表示单段报警分支/包含清单规则是否使用；`requested_document_ids`与`missing_document_ids`记录问题中明确的CN专利、DOI及精确完整题名解析所得的已登记版本，并标记当前检索范围缺失项。`requested_document_missing`为醒目notice。仅检索时全部缺失为“缺少证据”，部分缺失返回已有原文；生成时把缺口一同传给模型，以资料为依据回答，不能假装完成完整比较。全部无证据时保留明确缺口，不自动切回无依据的专业回答；普通交流可由用户关闭知识库。完整题名须不少于20字符且只对应一个已登记版本；相似题名、缩写和其他标准编号不自动限定来源。请求/响应结构未改变，无存储迁移。

第三轮为兼容新增返回字段，**不是可直接提交的请求参数**：

- `stats.requested_source_locators`为公开号→段号列表；`missing_source_locators`与`uncovered_source_locators`为`{document, clause}`数组，分别表示发布库缺段、已有段但预算/检索未完整覆盖。`uncovered_document_ids`表示指定资料未取回。
- `stats.ambiguous_source_locators`记录只给段号未给公开号的请求；此时说明来源不明，不跨文献猜测。`heading_fragments_skipped`为普通查询抑制的短标题数量。
- `evidence.selection_required`为请求范围内应一起保留的依据标记；不是专家认定或证据可信度。预算不能容纳全部必需证据时，不再减少其中一份后生成完整结论，而回退原文。
- `requested_locator_missing`、`ambiguous_source_locator`、`required_evidence_uncovered`、`required_context_fallback`均为醒目notice。仅检索时部分缺段/覆盖不足为原文摘录，全部无法取回为缺少证据；生成时收到明确缺口。必要证据无法一起放入模型预算时仍返回原文。上述返回字段不变，新增输入开关见前文。

例：`CN107544337B说明书[0047]`定位到当前已发布的该段及其第5、6页；`CN107544337B第22至24段`按段号范围处理。多资料请尽量在每个编号后写清段号；简单并列资料共用末尾段号也支持。范围逆序或超过32段返回400，提示缩小范围。段落列表来自已登记知识单元，不保证未纳入的原PDF部分已被索引。

编号说明书的unit_metadata可含pdf_pages、source_spans和source_incomplete。source_spans的start/end为当前content中的Python字符偏移（end不包含），content_sha256对应这个范围的UTF-8文本；父段补回时同步调整偏移。clause_incomplete同时反映未补齐父段和来源边界不完整。完整页号保存在pdf_pages，pdf_page保留首个页号兼容旧客户端。

## 0.4会话与流式接口

这些接口沿用同源CSRF和仅本机访问约束。会话归属依赖当前浏览器的Django会话Cookie，不代表生产身份认证；读会话时必要会创建本地会话Cookie。

| 接口 | 请求/响应 |
|---|---|
| GET/POST `/api/conversations` | GET返回最近100个未归档会话，`?archived=1`查归档；POST可选title，返回201与id |
| GET/PATCH `/api/conversations/{id}` | GET含最近100轮；PATCH接受title、archived，归档可恢复，不物理删除 |
| POST `/api/conversations/{id}/turns` | 接受AskRequest当前问题/背景/开关，禁止客户端history；返回202轮次id，服务读取最近4个completed轮次 |
| GET `/api/turns/{id}` | 当前状态、已保存/实时部分回答和最终result |
| GET `/api/turns/{id}/events` | 真实SSE，支持`?after=事件序号`；phase、delta、result、cancelled、error，心跳不作为内容 |
| POST `/api/turns/{id}/cancel` | 请求停止排队/推理；cancelling转cancelled，已完成结果不改为取消 |
| POST `/api/model-test` | 只测试服务端当前配置的回答模型，不接受任意URL或密钥参数 |

phase包括waiting/retrieving/evidence/generating；delta含text。result与原问答响应结构一致，是最终权威内容；若校验失败，result可以用完整原文替换此前流式草稿。取消/失败内容不作完成回答，不进入后续模型历史。断开页面流不会自动停止后台推理，重新打开会话可读取结果；服务进程中断的旧轮次按读取时的90秒阈值标记interrupted，未实现跨进程任务恢复。

模型暂不支持流式时可配置llm.streaming:false，页面等待完整回答后一次显示；仍使用会话事件连接传送phase/result，不生成假的逐字delta。stats.streaming_enabled记录本轮是否启用模型流式，不代表响应正确或GPU已立即释放。

同步`/api/ask`仍返回完整JSON，新增可选history，仅允许user/assistant文本，最多12条，每条最多8000字符，视作不可信对话上下文；会话接口始终使用服务端历史而不接受这个字段。历史用户问题以context通路补充召回，当前question不替换；历史助手引用编号去除，旧回答不成为本轮知识依据。模型预算不足时移除较早历史/非必需证据，不裁断当前问题或必要依据。

新增迁移`0002_local_conversations`只创建Conversation/ChatTurn及单会话活动轮次约束，无知识表迁移、不重建向量、不导入资料。历史result保存当时的证据版本，不代表当前发布/适用性状态。完整使用与边界见WORKSPACE_04.md。

## 资料生命周期（原接口保留）

- `POST /api/ingest`：推荐multipart的file、version和JSON字符串metadata；兼容base64、filename方式。单文件≤20MB。先留存原件并返回HTTP202与task_id（响应字段id），worker完成后产生草稿；不是同步成功/自动发布。metadata除原字段外支持domain、language、material_type、access_status。
- `GET /api/tasks`与`GET /api/task/{id}`：真实queued/running/completed/failed状态；completed时result.id为资料版本。
- `GET /api/status`：真实版本/正文/向量统计、四个方向、服务版本与worker心跳。
- `POST /api/publish`：document_id、reviewed:true。存在解析提示时另需acknowledge_warnings:true；count_as_qualified:true还需review_note。流程示例和简短通报不允许计为合格正文。
- `POST /api/withdraw`：document_id及reason。停止该版本检索，不删除历史。
- `GET /api/document/{id}/history`：版本列表和该版本操作记录。
- `GET /api/document/{id}/export?format=json|md`：规范单元导出。
- `GET /api/original/{id}`：精确取得该版本原件。
- `POST /api/reindex`：返回HTTP202索引任务，只编码已发布版本；任务完成前不代表编码完成。

source_kind枚举：project_document、standard、research、case_report、public_notice、reference、example。applicability_status默认为unknown，可记录reference_only或confirmed；confirmed是调用方提供的记录，不是系统自动审定。

## 自研模型

2026-11-21增量：部分知识回答的文本输入可含reading_structure（逐字steps/introduction、example_premise/optional_group），只是本轮原文阅读提示；不增加HTTP请求字段、模型工具调用、JSON输出或新接口要求。没有数据库或索引迁移。适配器会检查提示字段被误写为引用的情况，但不证明逐结论支持；自研模型仍需复测。结果及保留回退见[本轮记录](ANSWER_STRUCTURE_20261121.md)。

资料处理和检索不引用具体回答模型权重。模型适配器位于`rag_system/models/client.py`，当前分别实现Ollama embedding与OpenAI兼容文本回答。

若自研文本服务兼容`POST /v1/chat/completions`，在config.json修改llm的base_url、model、context_window、request_timeout及必要extra_body；鉴权只填写api_key_env环境变量名，不写入密钥。同步接口使用非流式messages，流式会话使用标准SSE delta并检查finish_reason；不支持流式可配置llm.streaming:false。不同tokenizer与服务端截断行为需联调验证。

多模态输入及模型内部的信号编码不是本次已实现能力，后续应在独立适配器承接；原问题、检索证据和信号结果的业务分工保持一致。

## 部署边界

仅监听本机，未实现生产级身份认证和多人审批。模型离线、上下文超限、引用编号不合法时返回原文摘录及warnings。PostgreSQL连接来自服务端DATABASE_URL环境变量；核心模拟测试显式传入临时SQLite路径，DRF测试使用独立test_zhiju，不能指向正式zhiju。

真实资料的上下文预算修复：同一来源的版本/范围/适用性信息在模型输入中仅保留一次；超限时依次移除末尾证据单元并在warnings/notices提示，不在生成阶段裁断原文或丢弃业务条件。保留单元是否覆盖完整父段另看clause_incomplete；若一份证据仍放不下，回退原文。stats分别报告retrieved_evidence_count与generation_evidence_count。

四方向业务复核后，英文来源优先保全输入证据，必要时在原配置上限内减少本轮max_tokens；不会裁断原问题或原文。token预算不足/回答被截断仍保留原文供核对。retrieval新增max_english_evidence_chars=1600，首候选登记语言为en时启用，默认max_evidence_chars=1000保持中文行为。原文位置在返回evidence中不变，prompt内英文位置采用已登记parent_id及章节；没有接口或索引迁移。

专业追问有证据却被模型明确拒答时，最多一次不带历史的生成重试；检索证据不变，仍走相同适配器和引用/文字对照。stats.history_fallback_attempted/history_fallback_used记录是否尝试/采用；usage.history_retry是第二次用量，顶层usage保留第一次用量，不能误作合计。history_context_retried/history_context_retry_failed为详情通知。第二次内容不增量拼接到第一次草稿，最终result按现有协议替换；取消信号仍有效。

跨语言补召回沿用现有请求；match_reasons可含question:cross_language_number，表示共享数字与语义共同支持的候选，不是可信度。仅英文提问且已指定中文来源时，retrieval.scoped_cross_language_min_similarity默认0.35（候选阈值，未经独立专业校准），不修改embedding权重或索引。资料scope仍在返回元数据中，模型输入不再含此描述性简介；结构化适用性字段和原文不变。各语言按保守预算可减少本轮max_tokens，不保证采用配置上限。


## 2026-11-19报告来源与回答检查补充

question支持已登记报告代码的完整排版变体及NRC RIS/IN编号，不保证识别未登记的其他标准号。响应原字段保留；stats.usage可新增answer_repair（格式修复是否完成）及unprovided_expansion_removed（是否移除原文未提供的括号释义）。这些状态不是专业语义通过。

原问题、资料版本、原件及向量格式不变，无数据库迁移或旧库自动重处理。自研模型仍用原文本chat/completions协议，没有新增工具调用或结构化解码要求，仍需验证tokenizer、生成质量与超时。详细复测和辅助检查返回字段见RELIABILITY_FIX_20261119.md。

补充返回：多段回答可有validation.reference_alignment及stats.usage.reference_alignment，status为checked_heuristic_only/needs_review/unavailable，另有flagged_claims及semantic_support_proven:false。needs_review主提示要求回原文核对，unavailable进入详情；都不是结论支持证明。已有单元JSON可新增entity_type:translation_auxiliary及translation_of关系约定，来源language:bilingual；译文只与同父段原文一起返回，预算不足不单独返回。没有数据库表迁移；当前已处理资料见修正记录，不会自动重处理旧资料。语言筛选en/zh包含bilingual，bilingual仍只匹配双语。

补充修复用量：stats.usage.named_source_retry记录明确来源、证据完整时对拒答的单次重试attempted/used；repair_budget_mode:base_options_source_preserved表示修复推理预算不足，保留原文并恢复普通模型选项。repair_extra_body/repair_max_tokens只作用于有界修复，非新增服务协议要求。模型特有选项不支持时应清空，不能假定自研模型支持Ollama的reasoning_effort值。

2026-11-20兼容补充：stats.usage.generation_evidence_citations为一次修复实际送入生成的引用编号。QA据此返回实际采用的evidence，保留原citation，不重新编号，retrieved_evidence_count仍表示初取数量；缩减说明仍用context_reduced。缺失部分来源不再阻止已取证据的单次拒答重试，缺口仍传给模型。未增加请求必填字段、数据库表或模型工具协议。修复usage不是所有推理尝试的总费用。可独立运行scripts/check_answer_model.py；配置切换步骤见PRE_MODEL_DELIVERY_20261120.md。

最终补充：生成已有依据且部分指定资料缺失时，validation.source_coverage可为partial。系统仅替换单独成行的统一全部拒答模板，并追加检索确认的缺失资料编号；不改写专业结论。没有依据时仍可完整拒答。单来源逐字枚举如覆盖原文同一可选集合的全部选项，可恢复该原文“至少一项”限定；不对释义、混合来源或集合子集自动加条件。新增限定检查不构成完整语义审定。

继续修正：focus_sentences、translation_terms仅为模型文本输入中的可选阅读/译词提示，原文保留；没有新增HTTP请求必填字段、存储格式或目标模型结构化输出要求。详情及未通过项见ANSWER_BOUNDARIES_20261120.md。

多子问补检索兼容补充：stats可新增question_part_count与unselected_question_part_indices（从1起），仅记录字面子问候选的选择，既不证明覆盖，也不证明原文缺失。match_reasons可含question_part_1:keyword/semantic等来源；question_part_candidates_unselected通知用于核对选择情况。必要候选沿用selection_required及原文预算回退。请求参数、知识格式、索引和数据库不变，无迁移，无模型工具调用要求。详见QUESTION_COVERAGE_20261120.md。

该通知仅在详情显示，候选未选入的统计不传给模型当作资料缺口。跨语言指定来源的多子问可各保留第二语义候选，最多在原top_k上增加子问数，字符预算不变；只表示更多候选进入核对，不是相关性或结论正确保证。

部分保留新增可选validation.answer_completeness:partial及usage.answer_partial_fallback（used、段落数量、unresolved_references、retained_text_chars、semantic_support_proven:false）；主界面通知partial_answer_retained明确未答全。仍保留claim_support:not_automatically_verified，不能当作语义通过。usage.answer_compaction报告removed_exact_duplicates或concise_repair:not_adopted；精简未采用时保留原答。generation_evidence_citations继续同步实际证据，不重排引用；请求、数据库及模型协议无迁移。详情见PARTIAL_AND_CONCISE_20261120.md。

## 2026-11-21资源文件交付协议

### 范围、准备状态与显式版本更新

上传JSON/multipart增加可选source_id（逻辑资料ID）及new_source（布尔），互斥。source_id在接收及worker写入均验证，new_source遇已有同名Source拒绝；省略两者保留旧同名归组。新前端始终明确新增或更新，文件可改名。0004迁移增加Revision.original_filename/processing；旧版文件名回退Source.filename，原件及导出使用本版实际文件名。processing由处理程序记录，不是可上传伪造的字段。

documents/document新增coverage：mode为selected/file_text/unknown，label、completeness_verified:false、可空的pdf_pages_total/empty_pdf_pages及范围说明。新增retrieval_readiness：state、keyword_ready、ready_chunks、total_chunks、task_id、task_error、label；state有not_enabled/no_content/pending/queued/running/failed/ready，只统计未暂停且符合当前索引版本的向量，不代表全文完整。详情reading_blocks含label/pdf_pages/text/origin及可选withheld/withheld_reasons，既有body/units保留。新上传保存文字块边界和空页事实，旧记录不伪造统计。

首次HTTP启用的index任务关联revision_id/index_version。POST /api/reindex可传document_id针对已启用版重试，相同在途目标复用；省略仍为全局准备。任务响应新增可选revision_id。旧索引的失败不用于宣称当前准备失败，有效向量事实优先于无关历史任务。

GET /api/document/{id}/page/{page}返回原页PNG；非法页400、原件缺失404、组件缺失或渲染失败503。沿用本机访问控制，核对SHA后本地Poppler直接渲染，私有缓存不写知识库；原件DENY不变，不依赖浏览器PDF插件。配置、缓存和验证见[最新记录](DOCUMENT_CLARITY_20261121.md)。

### 对话回收站与资料启用操作补充

- `GET /api/conversations`默认排除deleted；`?archived=1`查询未删除归档；`?deleted=1`查询当前本机会话的回收站，优先于archived。
- `DELETE /api/conversations/{id}`返回200及`{id,deleted:true}`，仅标记移入回收站，保留全部轮次。可重复提交；有活动生成时返回400。所有者检查、CSRF及同源限制沿用，不提供物理清空。
- `PATCH /api/conversations/{id}`新增可选`deleted`布尔值；false恢复到最近对话，同时archived=false，true与删除使用同一检查。已删除记录只允许单独恢复或重复删除；恢复前禁止新增轮次、通过turn接口读取/订阅。对话详情GET仍可只读查看保存内容。
- 对话列表/详情新增`deleted`字段。需要先迁移`0003_conversation_deleted`并重启应用，旧数据默认false；旧客户端不使用新字段可继续工作。回滚旧代码前应先恢复回收站记录，避免旧客户端把这些记录当作普通对话；本轮不移除列或物理删除历史。
- `POST /api/publish`原字段不变；从未启用状态切换时，发布与创建reindex后台任务同一事务提交，响应新增`index_task_id`。同版已发布时补充记录不创建新任务。任务失败不等于发布自动回滚：文字检索仍可使用当前版本，语义检索准备需查看处理任务并可重新提交；入队本身失败则事务回滚。CLI直接发布保持既有行为，不自动创建HTTP任务。
- 页面“待检查”“启用检索”“已停用”分别对应既有draft、publish操作、withdrawn，底层资料状态名未改。资料仍按文件名归组，无新source_id入参。

操作、模拟回归及实际界面范围见[使用说明](USAGE_SIMPLIFICATION_20261121.md)。不改变回答模型协议、embedding权重或专业效能状态。

新增显式CLI输出`knowledge-resource-package.v1`，不是HTTP请求或自动导入协议。`body/units.jsonl`为unit_id/content；`metadata/units.jsonl`按unit_id关联来源版本、原文定位、角色/逐字实体、关系、附件、候选排除及审校状态；sources/attachments/summary/schema为JSON；provenance保存可重建快照；manifest登记冻结文件大小和SHA-256。数据字典及计数规则随包。

当前REST、数据库与向量格式不变，无迁移，无自动重处理或发布。规范单元通过member_unit_ids回查原检索片段，不可把新单元ID直接冒充现有API evidence的ID。旧导出接口不自动变为完整资源打包接口。详见[资源交付与命令](RESOURCE_DELIVERY_524_20261121.md)。

2026-11-21后续同步：当前HTTP无新增必填参数/端点；status新增可选`withheld_chunks`、`retrievable_chunks`，document列表新增`withheld_chunks`。单位JSON元数据新增resource_review、retrieval_status、context_requirements、context_review和source_attachments，存于既有JSON字段，无表迁移。必要上下文只关联同版本序号及正文指纹；evidence.parts新增clause，unit_metadata新增context_included、required_context_missing及合并的source_attachments；不改变citation编号规则或自研模型输入协议。

显式同步程序属于完整Django项目；默认仅出计划，`--apply`创建新处理版，`--publish`才发布，需review-note。过期源版本或正文不符则拒绝；不提供由启动/测试触发的同步。`source_attachments`原页链接仅在原件指纹一致、正整数页码时展示；XML节点/外部载荷缺口不伪造PDF页。详情见[接入记录](RESOURCE_CONTEXT_20261121.md)。

本轮原件响应兼容调整：HTML/HTM/XML按text/plain; charset=utf-8及Content-Security-Policy: sandbox返回，保留原字节，防止公开网页脚本在工作区同源执行。PDF原件及页码链接不变；资料解析正文仍在原详情接口查看。

### 资料维护与精确文献范围（2026-11-21后续）

- `POST /api/document/{id}/metadata`：可选title/version/equipment/condition、domain/language/material_type/source_url/publisher/scope/usage_note/access_status及note。白名单外字段拒绝；只从最新处理版本生成同Source新草稿，原件/正文/处理范围和旧发布版保留，新版不自动合格或启用。无实际变化返回原id及unchanged:true。heading/content不变的向量可复用，其他留待显式启用后准备。
- `GET /api/document/{id}/compare?base={id}&page=1&page_size=12`：同Source版本逐字对比，summary含unchanged/changed/added/removed/availability_changed，另返回metadata_changes、rows、total、base/target与scope；page_size最多50，合计超过8,000片段拒绝。比较只针对已保存片段和登记，不能声称PDF全文相同或语义等价；不统计单独定位变化。
- `POST /api/task/{id}/retry`：空对象，仅failed ingest允许；检查留存原件SHA及任务参数，创建关联的新queued任务。相同父任务已有queued/running/completed重试则复用；返回202。tasks/task增加可空retry_of及latest_retry:{id,status,document_id}。原任务失败记录保留，不能用此接口换文件或参数；reindex沿用原定向重试。
- 问答及会话轮次的knowledge_filters增加可选`document_id`，指精确Revision ID；与domain/language同时提供时取交集。缺失、未启用、已替代、全部暂停或筛选后为空均不放宽，notices包含selected_revision_unavailable。后续新版发布不自动改变旧会话范围。仅检索、关键词、语义及预测/历史补召回都受该边界限制，关闭use_knowledge仍普通聊天。
- 先迁移0005_processingtask_retry_of再启动应用/worker，并构建前端。旧客户端不发送新字段保持旧行为；旧任务关联为空，知识库结构及embedding版本不变，自研回答模型协议不变。回滚旧代码可保留新增可空列，不删除历史任务。

操作及实际验证见[资料维护记录](DOCUMENT_ACTIONS_20261121.md)。本轮未执行生产资料编辑或失败重试，隔离接口测试包含worker完整执行；真实单篇两轮检索及范围恢复已验证。


## 2026-11-21限定词与资料扩充后续

兼容性新增：模型usage中可选optional_list_normalized表示简单字面清单的原文限定/布局已规范化，不代表专业正确。证据unit_metadata.parts每项可含parent_id，表示实际同版合入父段；不能把它当额外用户输入。无新增请求字段、数据库迁移或模型工具调用要求。前端原件窗口按当前正文块页码定位；已知页数与未知覆盖率分别显示。 详情见[本轮记录](QUALIFIER_AND_COVERAGE_20261121.md)。


## 2026-11-22后续

模型普通文本输入的证据内部可含validation_scope逐字范围句；字段名不是引用，不要求模型工具调用。HTTP请求/响应、配置与数据库表不变；仅在明确数据来源且引用原文明示工业设备时检查工业范围漏项，失败沿用原有修复/回退。自研回答模型不需要重建现有embedding向量。 详见[本轮记录](CURATED_EXPANSION_20261122.md)。

无需数据库迁移。已生成回答的stats.usage可含comparison_used_original_wording，表示修复后有一行采用同一引用的短原段。PDF图表及公式转录保留原件页，表形展示仅处理列数一致的表格单元。见[逐条证据对照与审校](EVIDENCE_REVIEW_20261122.md)。

## 文献分类

- `GET /api/categories` 返回含稳定 key 和 label 的分类列表。四个内置键沿用原值；`POST /api/categories` 接收 `{"label":"一回路管道"}`，成功返回 201 和新分类的 key。数据库对规范化名称建立唯一约束。启动时无需添加种子资料。
- 上传的 `metadata.domains` 是选填的 key 数组，空数组即待分类。显式数组优先；仅有旧字段 `domain` 时按一个标签解释，旧值 unassigned 对应空列表。多选时旧接口字段 domain 返回首个标签。新客户端应优先读取 domains。
- `POST /api/document/{id}/categories` 接收 `{"domains":["rotating","valves"],"previous":["rotating"]}`。修改指定版本的分类登记并记录变更前后键。其余版本、原件、正文、向量和启停状态保留。无须重新上传或重新发布。并发修改冲突返回 409，重新载入后再提交。
- 提问和检索沿用 `knowledge_filters.domain`。省略或空值检索全部可检索片段，包含待分类资料。给定键匹配该版本的任一标签；unassigned 只匹配未分类资料。仍执行既有发布、暂停及语言筛选。分类用量按各方向分别计数，多标签文献在不同方向均可出现。
- 迁移 `knowledge.0006_document_category` 新增自定义分类表。原版本的分类在读取时兼容，无须回填知识正文、重建向量或重生成旧回答。
