# 台账维护说明

本目录只登记获取、建设和验证进度，不存放原文、内部审核细节、密钥或完整信号数据。CSV采用UTF-8编码，保留source_id/case_id便于关联，不能把表中一行等同于已经入库。

## 资料台账

[source_register.csv](source_register.csv)登记资料需求、公开入口、已发布资料及保留草稿的英文报告。本轮新增24份的精确版本、原件SHA、发布版本ID、许可与纳入范围见[本批次台账](public_batch_20261118.csv)，段落排除记录见[处理排除表](public_batch_20261118_exclusions.csv)，未纳入的获取尝试见[待处理清单](public_batch_20261118_pending.csv)。内部项未取得原件，标准全文及INIS论文仍需获取；这些台账不包含专业正文。

| 字段 | 含义 |
|---|---|
| source_id / priority | 稳定台账编号与获取优先级，P0优先 |
| source_kind | 与接口一致的资料性质；不表示已获准使用 |
| title_or_request / version_or_date | 已核实题录或明确的索取类别；未知版本不猜填 |
| knowledge_gap / provider_or_channel | 需要补的知识与资料提供部门/渠道 |
| evidence_available / acquisition_status | 实际可见的是原件、全文、摘要还是题录；当前获取状态 |
| usage_rights_status | 许可与用途核对情况；公开不自动等于可整篇复制 |
| project_applicability | unknown/reference_only/confirmed，必须有依据才改变 |
| source_url / next_action / checked_on | 原始入口、下一步具体动作和核查日期 |

收到资料后填写接收模板并登记原件指纹，不直接把台账状态改成“合格”。有不同版本或多个文件时建立版本/附件清单；不要覆盖先前核对依据。

## 评测问题台账

[evaluation_questions.csv](evaluation_questions.csv)包含28个待验证场景。candidate_source_ids只是依据题目列出的资料获取方向，尚未证明资料中确有答案。

gold_binding明确是否仍需绑定实际原文；status当前均为未运行。正式评测前将问题复制到评测案例模板，核对正确版本、位置和可回答范围，再冻结输入与gold。模拟权限/任务/回退场景也需实际测试，不能根据设计说明填写通过。

requirement_ids关联[需求映射](../REQUIREMENTS.md)，让每项验证对应具体要求。真实评测结果保存在批准的数据区，仓库可保存无敏感内容的结果摘要和运行方法。

## 待核实项

[open_decisions.md](open_decisions.md)集中登记真实接口、资料、环境与验收口径。确认时补记录位置、日期、结论和受影响工作包，不凭口头假设写成已完成。
