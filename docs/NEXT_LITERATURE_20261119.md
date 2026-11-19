# 下一批资料与自研模型预留问题

日期：2026-11-19。当前重点转向资料覆盖和可复查评测，不再反复调当前8B模型提示。本轮没有修改应用代码、前端、配置或现有发布知识。

## 本轮已经完成

核验7个原始来源，实际取得6份原件（4份PDF、2份HTML），保存在本机data/research/20261119-literature；manifest.json记录原始网址、取得状态、文件字节数和SHA-256。另1份抓取失败，未伪造全文。逐项记录见[资料台账](registers/research_batch_20261119.csv)。这些是研究留存，未导入数据库、未发布或编码；当前可检索仍26份，不能把下载数量当入库数量。

| 方向 | 原始资料与取得状态 | 可补的知识及边界 |
|---|---|---|
| 松脱部件 | [基于EMD与坐标寻优的松脱件定位方法](https://journal.buct.edu.cn/article/2021/1671-4628/2021-4-57.htm)，2021，已取得HTML全文 | 平板试验、多传感器选择；不把实验偏差当现场机组成绩。全文复制/项目使用范围未确认 |
| 松脱部件 | [Model-based localization and mass-estimation methodology of metallic loose parts](https://www.kns.org/files/jour/v52/52_4_22.pdf)，2020，已取得10页PDF | 有限元及冲击/缩比结构试验；首页为CC BY-NC-ND 4.0，企业项目使用范围未确认，不发布 |
| 关键阀门 | [A multi-layer approach to DN 50 electric valve fault diagnosis using shallow-deep intelligent models](https://bura.brunel.ac.uk/bitstream/2438/28953/1/FullText.pdf)，2021，已取得16页PDF | 振动和声学诊断实验；首页为CC BY-NC-ND 4.0，一回路特定设备适用性与项目使用范围未确认 |
| 主泵/旋转机械 | [NRC IN 2005-08](https://www.govinfo.gov/content/pkg/GOVPUB-Y3_N88-PURL-LPS126182/pdf/GOVPUB-Y3_N88-PURL-LPS126182.pdf)，已取得4页PDF | 泵轴振动与开裂运行经验；RCP和BWR再循环泵分别保留，不混称PWR主泵案例。信息通报不是完整案例报告或本项目批准要求 |
| 主泵/旋转机械 | [NRC RIS 00-002](https://www.nrc.gov/documents-reports/generic-communications/regulatory-issue-summaries/2000/ri00002)，已取得官方HTML | 主泵密封问题背景及历史范围，不能据此给出现场报警定值 |
| 其他一回路关键设备 | [Steam Generator Tube Primary-to-Secondary Leakage](https://www.nrc.gov/reading-rm/doc-collections/insp-manual/technical-guidance/tgsgtubelkg.pdf)，2001-10-11版，已取得PDF | 蒸汽发生器一次向二次侧泄漏监测参考；历史检查技术指导，当前效力、外部引用条件和项目适用性未核对，不照搬参数 |
| 关键阀门 | [Fault diagnosis of nuclear power plant electric gate valves based on acoustic emission signals](https://re.public.polimi.it/handle/11311/1306462)，2025，题录已核验 | 机构库列出开放附件；本机抓取403，未取得全文，不以摘要代替实验正文 |

4份PDF的首页已渲染目视检查题名/机构/版本及首页许可。松脱件与DN50论文首页许可确认；正文尚未逐段专业复核。pypdf提示部分字体解析依赖不足，NRC历史PDF渲染有替代字体提示；未以抽取成功宣称复杂表格/公式可靠转化。HTML两份检查了实际题名及正文标识，排除仅取得登录页/错误页。

## 新冻结16题，尚未运行

[reserved_model_acceptance_v1.json](evaluation/reserved_model_acceptance_v1.json)包含4方向各3道原文绑定题，共12题；另有4道“本机组已批准定值/现场处置”边界题。绑定现有4个公开专利原件SHA及段号，未把新取得但尚未核对的资料混入评测依据。

已运行的只是结构校验：编号唯一、冻结原件在当前发布范围、所需段号存在。没有运行检索或回答，没有为这些题调规则，没有通过/失败成绩。JSON内容语义指纹（evaluate_rag.fingerprint）为56d5fc80cef6a4c99afba561f94ec92338a755f0f6679c2f0fcc64c2fe4a86f7。

预留给自研模型首次接入时使用，继续保留原24/26题作开发回归。新题不等于专家审定的独立验收：自研模型训练语料是否见过这些内容尚未核对；若首次测试后据此调优，后续应登记为开发集，不再称未见题。问题、答案标记和人工核对要点都不应自动导入知识库或作为训练语料。

## 当前资料质量疑点

现有CN109214595A的[0026]呈现连续的“序号/测点/权重”表格展平文字，可能存在列关系或数字黏连。该段未纳入新题的必要证据，已明确登记；未修改原文、删除单元或撤回整个来源。需要对照原PDF逐格核实，不能凭模型补回权重。本轮不据此启动用户暂停的复杂表格解析开发，也不把现有资料指纹审计当准确性证明。

本轮工作没有增加已发布参考字数或合格验收字数。后续实际入库需先完成使用条件、相关章节及原文定位核对；符合范围的文字先整理，不用整本文献或历史通报凑字数。运行新题须由明确的评测操作触发，默认启动/测试不自动执行。

2026-11-19后续状态：NRC IN 2005-08已核对6段并发布参考，现有[0026]表格已形成修正版本；当前27份/1,589单元。上文留存阶段的“未入库”是历史状态，具体更新见[核对与入库记录](DATA_REVIEW_20261119.md)。2025阀门机构库的失败细分为网页工具403、本机TLS证书校验失败，未关闭证书校验强行下载。

2026-11-19继续更新：此前5份未入库原件中，RIS 00-002及2001蒸汽发生器泄漏指导已选段核对并发布，其余3份使用条件未确认继续留存。另补两篇CC BY 4.0论文，累计31份/1,615单元，全部编码；中文102,028及合格0不变。新增资料、原件版本和真实问答问题见[补充与实测](LITERATURE_ADDITIONS_20261119.md)。16道预留题仍未运行。
