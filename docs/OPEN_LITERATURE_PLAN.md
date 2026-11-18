# 一回路公开专业资料建设计划

更新：2026-11-18。当前主线按用户确认的四类设备展开，以中英文公开文献与知识为主。采购方手册/规程用于项目定值、测点配置和实际适用性核对，不再把“内部资料尚未取得”当作公开知识建设不能开始的理由。

## 四类方向与筛选边界

| 方向 | 优先收集的正文 | 解决的问题 | 检索线索（用于找资料，不是知识结论） |
|---|---|---|---|
| 松脱部件 | 撞击声学监测、传感器布置、传播/定位、误触发分类、完整验证报告 | 如何识别事件、解释特征与回查依据 | 核电 松脱部件 监测 故障诊断；loose parts monitoring / impact localization / primary circuit |
| 主泵/旋转机械 | 主泵振动、轴承/转子、机械密封、信号验证、状态监测与故障诊断 | 特征与故障机理、干扰因素和验证条件 | reactor coolant pump condition monitoring / bearing fault diagnosis / mechanical seal |
| 关键阀门 | 与一回路相关的电动/气动阀、执行机构、泄漏/卡涩、声学与电流诊断 | 阀门状态、执行机构退化与诊断证据 | 核电 一回路 阀门 故障诊断；motor-operated valve diagnostics / acoustic leak detection |
| 其他关键设备 | 压力容器、稳压器、蒸汽发生器一次侧和一回路管道的直接相关监测诊断 | 设备特定机理、监测量与适用限制 | primary circuit equipment condition monitoring / reactor vessel vibration / primary-side diagnostics |

不以常规二回路、泛核安全、通用机器学习或不相关设备全文填充规模。其他堆型、非核旋转机械或安全设施研究只在确有方法参考价值时保留，明确可迁移与不可外推的范围。专利说明书不是已验证的项目设计，公开专利阅读也不授予技术实施权。

## 已有与本轮实际获取

| 资料 | 来源与用途 | 当前实际状态 | 限制与下一步 |
|---|---|---|---|
| CN107544337B 松脱部件触发数据智能分类 | [Google Patents](https://patents.google.com/patent/CN107544337B/zh)，类别、误触发与特征方法 | 已发布参考，45单元已编码 | 保留原文46/49维差异，非本项目参数 |
| CN113447977A 松动部件探测方法 | [Google Patents](https://patents.google.com/patent/CN113447977A/zh)，工况与振动联合判断 | 已发布参考，120单元已编码 | 布置与压力数值为专利实施例 |
| Reactor Coolant Pump Monitoring and Diagnostic System，CONF-901090-1，1990 | [DOE OSTI题录](https://www.osti.gov/biblio/6979081)、[7页原件](https://www.osti.gov/servlets/purl/6979081)，泵监测与诊断方法 | 已下载原件，经后台任务整理为英文草稿；未发布/未编码 | EBR-II钠冷快堆原型研究，不能写成压水堆主泵已验证；嵌入OCR有错误，需逐段核对 |
| NUREG/CR-4234 Vol.1，June 1985，电动阀老化与服役磨损 | [DOE OSTI题录](https://www.osti.gov/biblio/6495622)、[123页原件](https://www.osti.gov/servlets/purl/6495622)，阀门退化与诊断线索 | 已下载原件，经后台任务整理为英文草稿；未发布/未编码 | 确认是第一卷；并非全部属于一回路，需筛选直接相关章节并核对表格与OCR |

两份英文资料为真实获取，经过HTTP202入库任务进入草稿。仅对照了题名、版本和前部内容，不声称全文专业核对完成。原件保留在本机`data/originals`，不随代码仓库分发。当前已发布中文正文仍为10,417字，验收合格登记仍为0。

## 已核验入口，尚未取得可用全文

- 《反应堆关键设备健康监测与故障诊断技术研究进展》，2023，核动力工程44(3)：[期刊原始入口](https://hdlgc.xml-journal.net/cn/article/pdf/preview/10.13832/j.jnpe.2023.03.0008.pdf)。优先核对主泵、阀门和其他一回路设备章节，全文使用范围与解析尚待完成。
- Design Specificities and Functional Verification of Loose Part Measurement System in VVER，2018，DOI 10.13832/j.jnpe.2018.05.0117：[INIS题录/摘要](https://inis.iaea.org/records/74389-axn94)。摘要不能冒充完整设计验证报告，继续获取原论文。
- IAEA NP-T-1.2 / STI/PUB/1323，2008，在线监测与设备诊断：[原始PDF](https://www-pub.iaea.org/MTCD/Publications/PDF/Pub1323_web.pdf)。82页，PDF第4页版权声明要求使用文本前取得许可；本轮只登记入口与相关性，未将全文写入知识库。公开下载不等于开放文本使用许可。

## 准入与执行

1. 优先期刊/研究机构/NRC/DOE/专利发布平台；登记原始页面与原件链接，保存原件指纹。
2. 记录中英文、设备方向、原始题名、版本、作者/机构、材料类型、获取与使用条件。
3. 全文进入草稿；对照原件核对关键术语、否定、数字、表头与页码。图表未转化时明确缺口，不由模型补写。
4. 确认直接相关范围后发布参考内容并建立索引；资格/验收登记另做，不能用“发布成功”替代。
5. 每个方向先绑定可回答、不可回答、条件限制、指定来源和指定位置的问题，再持续扩量。

后续重点是主泵与阀门的中文原文、英文草稿的章节筛选，以及其他关键设备的直接相关资料。出版著作仅收录明确开放许可或项目已获准使用的内容；正式交付的复制/再分发范围单独核对。资料题录、处理草稿、可检索正文和合格验收正文分开统计。
