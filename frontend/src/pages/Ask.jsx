import React from "react";
import {
  Button,
  Input,
  Select,
  Spin,
  Switch,
  Collapse,
  Tooltip,
  Alert,
} from "antd";
import { domains, typeNames } from "../lib/catalog";
import Icon from "../components/Icon";

const { TextArea } = Input;
export default function Ask({
  openDetail,
  askDomain,
  setAskDomain,
  question,
  setQuestion,
  context,
  setContext,
  facts,
  setFacts,
  useKnowledge,
  setUseKnowledge,
  retrievalOnly,
  asking,
  ask,
  answer,
  answerText,
  evidence,
  activeCitation,
  recent,
  setAnswer,
}) {
  const isGeneral = answer
    ? answer.stats.retrieval_skipped === true
    : !useKnowledge;
  return (
    <div className="ask-layout">
      <section className="ask-main">
        <div className="panel question-panel">
          <div className="question-caption">
            <span>
              <Icon name="search" size={17} />
              提出问题
            </span>
            <Select
              aria-label="问答资料方向"
              disabled={!useKnowledge || asking}
              value={askDomain}
              onChange={setAskDomain}
              options={[
                { value: "", label: "全部设备方向" },
                ...domains.map((d) => ({ value: d.key, label: d.label })),
              ]}
            />
          </div>
          <TextArea
            aria-label="问题"
            className="question-input"
            placeholder={
              useKnowledge
                ? "输入专业问题，也可以指定文献编号和说明书段号；先查资料，再组织回答。"
                : "直接交流、计算、翻译或整理文字，本次不查询知识库。"
            }
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            autoSize={{ minRows: 3, maxRows: 7 }}
            maxLength={1500}
            onPressEnter={(e) => {
              if (e.ctrlKey || e.metaKey) {
                e.preventDefault();
                ask();
              }
            }}
          />
          <div className="composer-footer">
            <label>
              <Switch
                aria-label="查知识库"
                checked={useKnowledge}
                disabled={asking}
                onChange={setUseKnowledge}
              />
              查知识库
              <span className="knowledge-switch-state">
                {useKnowledge ? "已开启" : "已关闭"}
              </span>
            </label>
            <span className="keyboard-hint">Ctrl + Enter</span>
            <Button
              type="primary"
              onClick={() => ask()}
              loading={asking}
              icon={!asking && <Icon name="arrow" size={17} />}
            >
              回答
            </Button>
          </div>
          <p className="knowledge-mode-hint" aria-live="polite">
            {useKnowledge
              ? "先检索已发布资料，再生成回答并展示出处。"
              : "由本地模型直接回答，不查询知识库。"}
          </p>
          <Collapse
            ghost
            className="context-collapse"
            items={[
              {
                key: "retrieval",
                label: "只想看原文？",
                children: (
                  <div className="retrieval-only-option">
                    <span>只检索资料，不调用回答模型。</span>
                    <Button
                      disabled={asking || !question.trim()}
                      onClick={() =>
                        ask(question, askDomain, { retrievalOnly: true })
                      }
                    >
                      仅检索原文
                    </Button>
                  </div>
                ),
              },
              {
                key: "context",
                label: "补充监测背景（可选）",
                children: (
                  <>
                    <div className="context-fields">
                      {[
                        ["file_id", "当前文件"],
                        ["channel_id", "通道"],
                        ["measurement_point", "测点"],
                        ["equipment", "已知设备"],
                        ["condition", "已知工况"],
                      ].map(([key, label]) => (
                        <label key={key}>
                          {label}
                          <Input
                            value={context[key] || ""}
                            onChange={(e) =>
                              setContext({ ...context, [key]: e.target.value })
                            }
                            placeholder="未知可留空"
                          />
                        </label>
                      ))}
                    </div>
                    <label className="facts-label">
                      信号分析结果（JSON，可选）
                      <TextArea
                        rows={3}
                        value={facts}
                        onChange={(e) => setFacts(e.target.value)}
                        placeholder='{"source":"分析模块","features":[],"predictions":[]}'
                      />
                    </label>
                    <p className="small-note">
                      预测是待核实线索；原问题、计算事实与检索证据分别传入。
                    </p>
                  </>
                ),
              },
            ]}
          />
        </div>
        {!answer && !asking && (
          <div className="ask-start">
            <div className="ask-start-mark">
              <Icon name="book" size={32} />
            </div>
            <h2>是否查资料，由你决定</h2>
            <p>日常交流可以关闭知识库；查询专业依据时，开启后先检索再回答。</p>
            <div className="example-grid">
              {[
                ["直接计算 · 不查资料", "17乘以23等于多少？", false],
                [
                  "文献事实 · 查知识库",
                  "CN107544337B提到了哪些触发信号类别？",
                  true,
                ],
                [
                  "精确定位 · 查知识库",
                  "请摘录CN107544337B说明书[0047]。",
                  true,
                ],
              ].map(([label, q, searchEnabled]) => (
                <button
                  key={label}
                  onClick={() => ask(q, "", { useKnowledge: searchEnabled })}
                >
                  <span>{label}</span>
                  <p>{q}</p>
                  <Icon name="arrow" size={16} />
                </button>
              ))}
            </div>
          </div>
        )}
        {asking && (
          <div className="panel answer-loading">
            <Spin />
            <h3>正在处理问题</h3>
            <p>
              {retrievalOnly
                ? "正在检索已发布资料与完整段落…"
                : useKnowledge
                  ? "正在检索资料并组织带出处的回答…"
                  : "本地模型正在组织回答，本次不查询知识库…"}
            </p>
          </div>
        )}
        {answer && (
          <section className="panel answer-panel">
            <div className="answer-head">
              <span className="answer-brand">
                <span className="brand-logo small">
                  <span />
                  <span />
                  <span />
                </span>
                知据回答
                <span className="answer-retrieval-badge">
                  {isGeneral
                    ? "未查知识库"
                    : answer.response_kind === "knowledge"
                      ? "仅检索原文"
                      : "已查知识库"}
                </span>
              </span>
              <span className="answer-mode">
                {answer.mode}
                <i>·</i>
                {answer.response_kind === "conversation"
                  ? "即时回复"
                  : `${answer.stats.elapsed_seconds}s`}
              </span>
            </div>
            <div className="answered-question">
              {answer.retrieval_context.question}
              {!isGeneral && (
                <span>
                  本次范围：
                  {domains.find(
                    (d) =>
                      d.key ===
                      answer.retrieval_context.knowledge_filters?.domain,
                  )?.label || "全部设备方向"}
                </span>
              )}
            </div>
            <div className="answer-body">
              {answerText(answer.answer, !isGeneral)}
            </div>
            {(answer.notices || [])
              .filter((n) => n.display === "warning")
              .map((n, i) => (
                <Alert key={i} type="warning" title={n.message} showIcon />
              ))}
            {(answer.notices || []).some(
              (n) => n.code === "applicability_unknown",
            ) && (
              <div className="answer-scope">
                <Icon name="shield" size={15} />
                公开参考资料的工程适用性尚未确认，请对照原件和实际工况核查。
              </div>
            )}
            {!isGeneral && (
              <Collapse
                ghost
                items={[
                  {
                    key: "details",
                    label: "检索与核对详情",
                    children: (
                      <>
                        <ul className="warning-list">
                          {answer.warnings.map((w, i) => (
                            <li key={i}>{w}</li>
                          ))}
                        </ul>
                        <div className="trace-grid">
                          <span>
                            本次使用证据<b>{evidence.length} 段</b>
                          </span>
                          <span>
                            关键词候选<b>{answer.stats.lexical_candidates}</b>
                          </span>
                          <span>
                            语义候选<b>{answer.stats.semantic_candidates}</b>
                          </span>
                        </div>
                        <h4>使用的监测背景</h4>
                        <pre>
                          {JSON.stringify(answer.retrieval_context, null, 2)}
                        </pre>
                        <p className="small-note">
                          引用编号检查不能替代逐条结论和原文的专业核对。
                        </p>
                      </>
                    ),
                  },
                ]}
              />
            )}
          </section>
        )}
        {recent.length > 0 && (
          <section className="recent-questions">
            <h3>本次提问记录</h3>
            {recent.map((r, i) => (
              <button
                key={i}
                disabled={asking}
                onClick={() => {
                  setQuestion(r.question);
                  setAnswer(r.result);
                  setAskDomain(r.domain);
                  setUseKnowledge(
                    r.useKnowledge ?? !r.result.stats.retrieval_skipped,
                  );
                }}
              >
                <Icon name="clock" size={15} />
                <span>{r.question}</span>
                <Icon name="chevron" size={14} />
              </button>
            ))}
            <p>提问记录仅保留在当前页面会话，不自动组成多轮上下文。</p>
          </section>
        )}
      </section>
      <aside className="evidence-sidebar">
        <div className="evidence-sidebar-title">
          <div>
            <span className="eyebrow">
              {isGeneral ? "LOCAL ASSISTANT" : "ORIGINAL EVIDENCE"}
            </span>
            <h2>{isGeneral ? "本地模型回答" : "原文证据"}</h2>
          </div>
          {!isGeneral && (
            <span className="evidence-count">{evidence.length}</span>
          )}
        </div>
        {!evidence.length ? (
          <div className="evidence-placeholder">
            <Icon name="file" size={34} />
            <h3>
              {isGeneral
                ? answer
                  ? "本次未调用知识库"
                  : "知识库已关闭"
                : answer
                  ? "本次没有可用原文"
                  : "每条引用，都有出处"}
            </h3>
            <p>
              {isGeneral
                ? "关闭时由本地模型直接回答。需要原文依据时，开启“查知识库”后提问。"
                : answer
                  ? "请补充对应资料或核对指定版本、段号及设备方向。"
                  : "回答生成后，在这里核对资料版本、原文片段与页码。"}
            </p>
            {isGeneral ? (
              <div>
                <span>松脱部件</span>
                <span>主泵</span>
                <span>阀门</span>
                <span>其他关键设备</span>
              </div>
            ) : (
              <div>
                <span>资料版本</span>
                <span>PDF页码</span>
                <span>说明书段号</span>
              </div>
            )}
          </div>
        ) : (
          evidence.map((e) => (
            <article
              id={"evidence-" + e.citation}
              key={e.citation}
              className={
                "evidence-card " +
                (activeCitation === e.citation ? "focused" : "")
              }
            >
              <div className="evidence-card-top">
                <span className="citation-tag">{e.citation}</span>
                <span>
                  {typeNames[e.source_metadata.material_type] ||
                    "研究文献 / 专利"}
                </span>
                {e.selection_required && (
                  <Tooltip title="问题明确要求的资料或段落">
                    <span className="required-dot" />
                  </Tooltip>
                )}
              </div>
              <h3>{e.title}</h3>
              <div className="evidence-location">{e.location}</div>
              <blockquote>{e.content}</blockquote>
              <div className="evidence-actions">
                <button onClick={() => openDetail(e.doc_id)}>
                  查看该版本原文 <Icon name="arrow" size={13} />
                </button>
                <a
                  href={"/api/original/" + e.doc_id}
                  target="_blank"
                  rel="noreferrer"
                >
                  原件 <Icon name="link" size={13} />
                </a>
              </div>
            </article>
          ))
        )}
      </aside>
    </div>
  );
}
