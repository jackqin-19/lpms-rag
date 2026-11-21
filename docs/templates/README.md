# 模板使用说明

这些文件是可复用工作表和结构示意，不是专业资料，不得计入知识正文。复制后填写真实值，保留原模板；含原文、内部位置、人员和审核细节的实例存入项目批准数据区，不提交Git。

| 文件 | 用途 | 是否是当前REST请求 |
|---|---|---|
| [source_intake.template.json](source_intake.template.json) | 资料接收、版本、许可、处理覆盖及适用性登记 | 否；目标管理工作表，不能直接POST |
| [source_metadata.example.json](source_metadata.example.json) | 当前上传接口metadata对象示意 | 是；仅对应metadata字段，其他入库字段见接口说明 |
| [knowledge_unit.template.json](knowledge_unit.template.json) | 目标规范单元及出处、关系和附件结构 | 否；目标工作表，不等于现有导入接口 |
| [evaluation_case.template.json](evaluation_case.template.json) | 问题与gold证据绑定、范围及运行结果 | 否；评测计划，尚无批量评测执行器 |
| [review_record.md](review_record.md) | 原文与知识单元核对、缺陷和发布意见 | 否；人工核对记录 |

空字符串、空列表和null表示尚未填写，不代表全部适用、自动通过或内容不存在。只有按实际原件填写并核对后，才能改变状态。目标字段与现有`contracts.py`不同，不能将未来字段添加到当前API后假定被支持。

台账中每个候选资料用source_id关联接收工作表；收到原件后再填写指纹、版本和定位。评测题只有绑定实际gold原文并确定可回答范围后，才进入正式效果统计。

2026-11-21新增实际资源文件格式`knowledge-resource-package.v1`，字典、逐资料/单元核对CSV随每个生成包交付；不是将本目录目标模板直接写入数据库。CLI用法、最小新资料字段及复现边界见[资源交付准备](../RESOURCE_DELIVERY_524_20261121.md)。审校表从冻结包复制到新工作目录填写，不改原冻结件。
