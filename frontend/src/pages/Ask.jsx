import React, { useEffect, useRef, useState } from "react";
import {
  App,
  Button,
  Input,
  Select,
  Switch,
  Collapse,
  Dropdown,
  Spin,
  Alert,
  Tooltip,
  Drawer,
} from "antd";
import Icon from "../components/Icon";
import AnswerMarkdown from "../components/AnswerMarkdown";
import SourcePageLinks from "../components/SourcePageLinks";
import RawEvidenceCards from "../components/RawEvidenceCards";
import EvidenceText from "../components/EvidenceText";
import PanelResizeHandle from "../components/PanelResizeHandle";
import useMediaQuery from "../lib/useMediaQuery";
import { domains } from "../lib/catalog";
import { turnPassages } from "../lib/citationPassages";

const phases = {
  waiting: "等待本地模型",
  retrieving: "正在检索文献",
  evidence: "已找到原文",
  generating: "正在生成 · 引用待检查",
};
function SourceAction({ turn, inspect }) {
  const count = turn.result?.evidence?.length;
  if (!count) return null;
  const passages = turnPassages(turn);
  return (
    <button onClick={() => inspect(turn.id, passages?.keys().next().value)}>
      <Icon name="book" size={14} />
      {passages ? `引用 ${passages.size} 段 · 查看原文` : `取回 ${count} 段原文`}
    </button>
  );
}
export default function Ask({
  chat,
  status,
  openDetail,
  documentIntent,
  consumeDocumentIntent,
  documents = [],
}) {
  const { message, modal } = App.useApp();
  const [question, setQuestion] = useState("");
  const [useKnowledge, setUseKnowledge] = useState(true);
  const [domain, setDomain] = useState("");
  const [documentScope, setDocumentScope] = useState(null);
  const [search, setSearch] = useState("");
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [conversationsOpen, setConversationsOpen] = useState(false);
  const [sourceWidth, setSourceWidth] = useState(380);
  const desktopSources = useMediaQuery("(min-width: 1101px)");
  const desktopHistory = useMediaQuery("(min-width: 1400px)");
  const [backgroundOpen, setBackgroundOpen] = useState(false);
  const [background, setBackground] = useState({});
  const [facts, setFacts] = useState("");
  const scroll = useRef(null),
    nearBottom = useRef(true);
  const selected = chat.selected;
  const evidence = selected?.result?.evidence || selected?.draftEvidence || [];
  const answerPassages = turnPassages(selected);
  const hasFinalAnswer = answerPassages !== null;
  const passages = answerPassages || new Map();
  const primaryEvidence = hasFinalAnswer ? evidence.filter((e) => passages.has(e.citation)) : evidence;
  const otherEvidence = hasFinalAnswer ? evidence.filter((e) => !passages.has(e.citation)) : [];
  const otherSelected = otherEvidence.some((e) => e.citation === chat.citation);
  const [focus, setFocus] = useState({ occurrence: 0 });
  const isGeneral = selected ? selected.use_knowledge === false : !useKnowledge;
  useEffect(() => {
    if (!desktopHistory) setConversationsOpen(false);
  }, [desktopHistory]);
  useEffect(() => {
    if (!desktopSources) setSourcesOpen(false);
  }, [desktopSources]);
  useEffect(() => {
    if (!scroll.current) return;
    if (!chat.turns.length) scroll.current.scrollTop = 0;
    else if (nearBottom.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [chat.turns]);
  useEffect(() => {
    const last = chat.turns.at(-1);
    if (chat.sending && !last) return;
    if (last) {
      setUseKnowledge(last.use_knowledge !== false);
      setDomain(last.knowledge_filters?.domain || "");
    }
    const revisionId = last?.knowledge_filters?.document_id;
    const document = documents.find((item) => item.id === revisionId);
    setDocumentScope(
      revisionId
        ? {
            id: revisionId,
            title: document?.title || "已保存的指定文献",
            version: document?.version || "",
          }
        : null,
    );
    nearBottom.current = true;
  }, [chat.current?.id, chat.turns.at(-1)?.id]);
  useEffect(() => {
    if (!documentIntent) return;
    setDocumentScope(documentIntent);
    setUseKnowledge(true);
    setDomain("");
    setQuestion("");
    setBackground({});
    setFacts("");
    consumeDocumentIntent();
  }, [documentIntent]);
  useEffect(() => {
    if (!chat.citation || !sourcesOpen) return;
    const frame = window.requestAnimationFrame(() => {
      const article = document.getElementById((desktopSources ? "source-" : "drawer-source-") + chat.citation);
      const target = article?.querySelector('[data-citation-row="target"]') || article;
      target?.scrollIntoView({ block: "nearest" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [chat.citation, selected?.id, sourcesOpen, desktopSources, focus]);
  const inspectSources = (turnId, citation, occurrence = 0) => {
    setFocus({ occurrence });
    chat.select(turnId, citation);
    setSourcesOpen(true);
  };
  const send = async (q = question, options = {}) => {
    let signal = {};
    try {
      if (facts.trim()) signal = JSON.parse(facts);
    } catch {
      message.error("监测背景格式不正确，请检查后再发送");
      return;
    }
    const success = await chat.send(q, {
      use_knowledge: options.useKnowledge ?? useKnowledge,
      generate: options.generate !== false,
      knowledge_filters: documentScope
        ? { document_id: documentScope.id }
        : { domain },
      known_conditions: {
        equipment: background.equipment || "",
        condition: background.condition || "",
      },
      business_context: {
        file_id: background.file_id || "",
        channel_id: background.channel_id || "",
        measurement_point: background.measurement_point || "",
      },
      signal_facts: signal,
    });
    if (success) {
      setQuestion("");
      nearBottom.current = true;
    }
  };
  const rename = (row) => {
    let value = row.title;
    modal.confirm({
      title: "重命名对话",
      content: (
        <Input
          aria-label="对话名称"
          defaultValue={value}
          maxLength={120}
          onChange={(e) => {
            value = e.target.value;
          }}
        />
      ),
      okText: "保存",
      cancelText: "取消",
      onOk: () => chat.edit(row.id, { title: value.trim() || row.title }),
    });
  };
  const deleteConversation = (row) => {
    modal.confirm({
      title: "删除这段对话？",
      content: "对话将移入回收站，可随时恢复。文献和知识库不会受到影响。",
      okText: "移入回收站",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await chat.remove(row.id);
          message.success("对话已移入回收站");
        } catch (error) {
          message.error(error.message);
          throw error;
        }
      },
    });
  };
  const copy = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success("已复制");
    } catch {
      message.error("复制未完成，请手动选择文字");
    }
  };
  const exportChat = () => {
    const text = chat.turns
      .map(
        (t) =>
          `## 问题\n\n${t.question}\n\n## 回答${t.status === "completed" ? "" : "（未完成）"}\n\n${t.answer}\n\n` +
          (t.result?.evidence || [])
            .map(
              (e) =>
                `[${e.citation}] ${e.title} · ${e.version} · ${e.location}\n\n${e.content}`,
            )
            .join("\n\n"),
      )
      .join("\n\n---\n\n");
    const url = URL.createObjectURL(
      new Blob([text], { type: "text/markdown;charset=utf-8" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = (chat.current?.title || "对话") + ".md";
    link.click();
    URL.revokeObjectURL(url);
  };
  const renderSource = (e, prefix) => (
    <article
      id={prefix + "source-" + e.citation}
      key={e.citation}
      className={
        "source-passage " +
        (chat.citation === e.citation ? "selected" : "")
      }
    >
      <div className="source-passage-label">
        <span>{e.citation}</span>
        <small>{hasFinalAnswer && (passages.has(e.citation) ? "回答已引用 · " : "仅检索到 · ")}{e.version}</small>
      </div>
      <button
        className="source-title"
        onClick={() => openDetail(e.doc_id)}
      >
        {e.title}
        <Icon name="arrow" size={14} />
      </button>
      <div className="source-location">{e.location}</div>
      {selected?.generate !== false && (
        <>
          {passages.has(e.citation) && (
            <details className="citation-comparison" key={selected.id + e.citation + (chat.citation === e.citation)} open={chat.citation === e.citation}>
              <summary>回答中引用此段的文字</summary>
              {passages.get(e.citation).map((excerpt, index) => <p key={index}>{excerpt}</p>)}
            </details>
          )}
          <EvidenceText item={e} excerpts={passages.get(e.citation)} occurrence={chat.citation === e.citation ? focus.occurrence : -1} />
          {e.unit_metadata?.context_included && (
            <div className="source-location">
              已合并必要原文上下文，出处分别保留
            </div>
          )}
          <SourcePageLinks evidence={e} />
        </>
      )}
      <div className="source-actions">
        <button onClick={() => openDetail(e.doc_id)}>查看资料</button>
        <a
          href={"/api/original/" + e.doc_id}
          target="_blank"
          rel="noreferrer"
        >
          打开原件 <Icon name="link" size={12} />
        </a>
      </div>
    </article>
  );
  const sourcePanel = (prefix = "") => (
    <>
      {!prefix && (
        <div className="source-panel-head">
          <div>
            <Icon name="book" size={17} />
            <strong>引用与原文</strong>
            <span className="count-badge">{hasFinalAnswer ? `引用 ${passages.size}` : `取回 ${evidence.length}`}</span>
            <button
              className="panel-close"
              aria-label="收起引用与原文"
              onClick={() => setSourcesOpen(false)}
            >
              <Icon name="close" size={16} />
            </button>
          </div>
          <span>{selected ? "所选回答" : "当前对话"}</span>
        </div>
      )}
      {prefix && (
        <p className="drawer-source-count">
          取回 {evidence.length} 段原文
        </p>
      )}
      {selected?.result?.mode === "原文摘录" && (
        <div className="evidence-note warning">
          {selected?.generate === false
            ? "本次仅检索原文，未调用回答模型。"
            : "本次保留原文摘录，请直接核对资料。"}
        </div>
      )}
      {evidence.length ? (
        <div className="source-scroll">
          <div className="evidence-note">
            {selected?.generate === false
              ? "原文已在对话中展示，此处核对来源与版本。"
              : hasFinalAnswer
                ? `回答标注了 ${passages.size} 段，共取回 ${evidence.length} 段。可逐段对照回答和原文。`
                : "公开参考资料 · 工程适用性需结合实际条件核对"}
          </div>
          {primaryEvidence.map((e) => renderSource(e, prefix))}
          {otherEvidence.length > 0 && (
            <details className="other-source-results" key={selected.id + String(otherSelected)} open={otherSelected}>
              <summary>其他检索结果（{otherEvidence.length}）</summary>
              {otherEvidence.map((e) => renderSource(e, prefix))}
            </details>
          )}
        </div>
      ) : (
        <div className="evidence-empty">
          <Icon name="book" size={28} />
          <h3>
            {isGeneral
              ? "本轮未查知识库"
              : selected
                ? ["queued", "running", "cancelling"].includes(selected.status)
                  ? "正在查找资料依据"
                  : "未找到可用原文"
                : "回答的依据，随时可查"}
          </h3>
          <p>
            {isGeneral
              ? "本地模型直接回答，未使用文献依据。"
              : "开启知识库提问后，在这里查看对应资料、版本和原文位置。"}
          </p>
        </div>
      )}
      {selected?.result?.stats && !isGeneral && (
        <Collapse
          ghost
          className="retrieval-inspector"
          items={[
            {
              key: "details",
              label: "检索与核对详情",
              children: (
                <>
                  <div className="inspect-metrics">
                    <span>
                      关键词候选{" "}
                      <b>{selected.result.stats.lexical_candidates || 0}</b>
                    </span>
                    <span>
                      语义候选{" "}
                      <b>{selected.result.stats.semantic_candidates || 0}</b>
                    </span>
                    <span>
                      取回原文 <b>{evidence.length}</b>
                    </span>
                  </div>
                  {(selected.result.notices || []).map((n, i) => (
                    <p key={i}>{n.message}</p>
                  ))}
                  <p>
                    引用编号和文字检查不能证明每项解释正确，请回到原文核对。
                  </p>
                </>
              ),
            },
          ]}
        />
      )}
    </>
  );
  const conversationRail = (
    <aside className="conversation-rail">
      <div className="conversation-rail-head">
        <h2>对话记录</h2>
      </div>
      <Button
        className="new-chat"
        icon={<Icon name="plus" size={16} />}
        disabled={!chat.ready || chat.sending}
        onClick={() => {
          chat.fresh();
          setDocumentScope(null);
          setQuestion("");
        }}
      >
        新建对话
      </Button>
      <Input
        aria-label="搜索对话"
        placeholder="搜索对话"
        prefix={<Icon name="search" size={14} />}
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        allowClear
      />
      <Select
        aria-label="对话列表范围"
        className="conversation-scope-select"
        value={chat.trash ? "trash" : chat.archived ? "archived" : "recent"}
        disabled={!chat.ready || chat.busy}
        onChange={(value) =>
          value === "trash"
            ? chat.showTrash(true)
            : chat.showArchive(value === "archived")
        }
        options={[
          { value: "recent", label: "最近对话" },
          { value: "archived", label: "已归档" },
          { value: "trash", label: "回收站" },
        ]}
      />
      <div className="conversation-list">
        <div className="list-caption">
          {chat.trash
            ? "删除的对话可在此恢复"
            : chat.archived
              ? "已归档"
              : "最近对话"}
        </div>
        {chat.conversations
          .filter((r) => r.title.toLowerCase().includes(search.toLowerCase()))
          .map((r) => (
            <div
              key={r.id}
              className={
                "conversation-item " +
                (r.id === chat.current?.id ? "active" : "")
              }
            >
              <button
                disabled={chat.sending}
                onClick={() => {
                  chat.open(r.id);
                  setConversationsOpen(false);
                }}
              >
                <Icon name="chat" size={16} />
                <span>
                  {r.title}
                  <small>{r.turn_count} 轮对话</small>
                </span>
              </button>
              <Dropdown
                trigger={["click"]}
                menu={{
                  items: chat.trash
                    ? [
                        {
                          key: "restore",
                          label: "恢复到最近对话",
                          onClick: async () => {
                            if (await chat.edit(r.id, { deleted: false }))
                              message.success("对话已恢复到最近对话");
                          },
                        },
                      ]
                    : [
                        {
                          key: "rename",
                          label: "重命名",
                          onClick: () => rename(r),
                        },
                        {
                          key: "archive",
                          label: r.archived ? "恢复对话" : "归档对话",
                          disabled: r.id === chat.current?.id && chat.busy,
                          onClick: () =>
                            chat.edit(r.id, { archived: !r.archived }),
                        },
                        { type: "divider" },
                        {
                          key: "delete",
                          label: "删除对话",
                          danger: true,
                          disabled: r.id === chat.current?.id && chat.busy,
                          onClick: () => deleteConversation(r),
                        },
                      ],
                }}
              >
                <button
                  className="conversation-more"
                  aria-label={"管理对话 " + r.title}
                >
                  <Icon name="more" size={16} />
                </button>
              </Dropdown>
            </div>
          ))}
        {!chat.conversations.length && (
          <p className="list-empty">
            {chat.trash
              ? "回收站为空"
              : chat.archived
                ? "暂无归档对话"
                : "开始提问后，会话将自动保存。"}
          </p>
        )}
      </div>
      <div className="conversation-privacy">
        <Icon name="shield" size={14} />
        <span>
          对话保存在本机
          <br />
          刷新后可继续查看
        </span>
      </div>
    </aside>
  );
  return (
    <div
      className="chat-workspace reading-workspace"
      style={{
        gridTemplateColumns: `${desktopHistory && conversationsOpen ? "220px " : ""}minmax(0, 1fr)${desktopSources && sourcesOpen ? " min(46%, var(--evidence-width))" : ""}`,
        "--evidence-width": `${sourceWidth}px`,
      }}
    >
      {desktopHistory && conversationsOpen && conversationRail}
      <section className="conversation-main">
        <div className="conversation-header">
          <div>
            <strong>{chat.current?.title || "新对话"}</strong>
            <span>
              {status?.llm_model || "本地模型"} <i />{" "}
              {useKnowledge ? "知识库问答" : "普通对话"}
            </span>
          </div>
          <div className="button-row">
            <Tooltip title="新建对话">
              <Button
                type="text"
                aria-label="新建对话"
                disabled={!chat.ready || chat.sending}
                icon={<Icon name="plus" size={17} />}
                onClick={() => {
                  chat.fresh();
                  setDocumentScope(null);
                  setQuestion("");
                  setSourcesOpen(false);
                }}
              />
            </Tooltip>
            <Button
              className="history-toggle"
              aria-pressed={conversationsOpen}
              onClick={() => setConversationsOpen(!conversationsOpen)}
              icon={<Icon name="chat" size={15} />}
            >
              对话记录
            </Button>
            <Tooltip title="导出对话与引用">
              <Button
                type="text"
                disabled={!chat.turns.length}
                aria-label="导出对话"
                icon={<Icon name="download" size={17} />}
                onClick={exportChat}
              />
            </Tooltip>
            <Button
              className="sources-toggle"
              aria-pressed={sourcesOpen}
              disabled={isGeneral}
              onClick={() => setSourcesOpen(!sourcesOpen)}
              icon={<Icon name="book" size={15} />}
            >
              引用与原文
            </Button>
          </div>
        </div>
        {chat.error && (
          <Alert
            type="error"
            showIcon
            title={chat.error}
            closable
            onClose={() => chat.setError("")}
          />
        )}
        <div
          className="message-scroll"
          ref={scroll}
          onScroll={(e) => {
            const el = e.currentTarget;
            nearBottom.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 100;
          }}
        >
          {!chat.ready || chat.loading ? (
            <div className="chat-loading">
              <Spin />
              <span>读取对话记录…</span>
            </div>
          ) : !chat.turns.length ? (
            <div className="chat-welcome">
              <div className="welcome-symbol">
                <Icon name="book" size={29} />
              </div>
              <span className="eyebrow">专业文献 · 原文可溯</span>
              <h2>{documentScope ? "在当前文献中提问" : "核电设备知识助手"}</h2>
              <p>
                {documentScope ? (
                  "可以查找本文献的研究对象、方法和原文出处。问题只在下方指定版本中检索。"
                ) : (
                  <>
                    围绕公开文献提问，查阅专业方法与研究依据。
                    <br />
                    也可以关闭知识库，与本地模型自由交流。
                  </>
                )}
              </p>
              <div className="chat-examples">
                {(documentScope
                  ? [
                      ["研究对象", "本文献研究的主要设备或对象是什么？", true],
                      ["方法步骤", "本文献提出的方法包括哪些主要步骤？", true],
                      [
                        "条件与限制",
                        "原文对方法的使用条件或限制有哪些说明？",
                        true,
                      ],
                      [
                        "查找原文",
                        "请查找本文献介绍主要方法的原文，并给出出处。",
                        true,
                      ],
                    ]
                  : [
                      [
                        "信号分类",
                        "CN107544337B提到了哪些触发信号类别？",
                        true,
                      ],
                      [
                        "工况与报警",
                        "CN113447977A在满足和不满足预设工况条件时，分别按什么条件报警？",
                        true,
                      ],
                      ["原文定位", "请解释CN107544337B说明书[0047]。", true],
                      ["普通对话", "请将“主泵振动监测”翻译成英文。", false],
                    ]
                ).map(([label, q, kb]) => (
                  <button
                    disabled={chat.busy}
                    key={label}
                    onClick={() => {
                      setUseKnowledge(kb);
                      send(q, { useKnowledge: kb });
                    }}
                  >
                    <span>
                      {label}
                      <Icon name="arrow" size={14} />
                    </span>
                    <p>{q}</p>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            chat.turns.map((t, i) => (
              <div className="chat-exchange" key={t.id}>
                <div className="user-message">
                  <span className="message-avatar user">你</span>
                  <div>
                    <div className="message-label">
                      用户 <span>第 {i + 1} 轮</span>
                    </div>
                    <p>{t.question}</p>
                  </div>
                </div>
                <article
                  className={
                    "assistant-message " +
                    (selected?.id === t.id ? "inspecting" : "")
                  }
                >
                  <span className="message-avatar assistant">
                    <Icon name="book" size={17} />
                  </span>
                  <div className="message-content">
                    <div className="message-label">
                      知据{" "}
                      <span>
                        {t.use_knowledge
                          ? t.generate === false
                            ? "仅检索原文"
                            : "已开启知识库"
                          : "未查知识库"}
                      </span>
                    </div>
                    {t.status === "completed" &&
                      t.generate !== false &&
                      t.result?.mode === "原文摘录" && (
                        <div className="turn-notice">
                          本轮保留检索原文，尚未形成完整回答。可点击引用核对，或分别提出子问题。
                        </div>
                      )}
                    {t.generate === false &&
                    t.status === "completed" &&
                    t.result?.evidence?.length ? (
                      <RawEvidenceCards
                        evidence={t.result.evidence}
                        openDetail={openDetail}
                        inspect={(ref) => inspectSources(t.id, ref)}
                      />
                    ) : t.answer ? (
                      <AnswerMarkdown
                        text={t.answer}
                        evidence={
                          t.status === "completed"
                            ? t.result?.evidence || []
                            : []
                        }
                        onCitation={(ref, occurrence) => {
                          inspectSources(t.id, ref, occurrence);
                        }}
                      />
                    ) : (
                      <div className="thinking-dots">
                        <i />
                        <i />
                        <i />
                        <span>{phases[t.phase] || "正在处理"}</span>
                      </div>
                    )}
                    {t.answer &&
                      ["queued", "running", "cancelling"].includes(
                        t.status,
                      ) && (
                        <div className="stream-status">
                          <i />
                          {t.status === "cancelling"
                            ? "正在停止生成…"
                            : phases[t.phase] || "正在生成 · 引用待检查"}
                        </div>
                      )}
                    {["failed", "cancelled", "interrupted"].includes(
                      t.status,
                    ) && (
                      <div className="turn-notice">
                        {t.error || "本轮未完成"}
                        <button onClick={() => setQuestion(t.question)}>
                          重新提问
                        </button>
                      </div>
                    )}
                    {t.status === "completed" && (
                      <>
                        {(t.result?.notices || [])
                          .filter((n) => n.display === "warning")
                          .map((n, k) => (
                            <div className="turn-notice warning" key={k}>
                              {n.message}
                            </div>
                          ))}
                        <div className="message-actions">
                          <Tooltip title="复制回答">
                            <button
                              aria-label="复制回答"
                              onClick={() => copy(t.answer)}
                            >
                              <Icon name="copy" size={14} />
                            </button>
                          </Tooltip>
                          <SourceAction turn={t} inspect={inspectSources} />
                          <span>
                            {t.result?.stats?.elapsed_seconds}s ·{" "}
                            {t.result?.mode}
                          </span>
                        </div>
                      </>
                    )}
                  </div>
                </article>
              </div>
            ))
          )}
        </div>
        <div className="chat-composer">
          {documentScope && (
            <div className="document-question-scope">
              <div>
                <strong>
                  {useKnowledge ? "仅查询本文献" : "普通对话 · 当前未检索"}
                </strong>
                <span>
                  {documentScope.title}
                  {documentScope.version ? ` · ${documentScope.version}` : ""}
                </span>
              </div>
              <Button
                size="small"
                disabled={chat.busy || chat.sending}
                onClick={() => setDocumentScope(null)}
              >
                查询全部资料
              </Button>
            </div>
          )}
          {chat.current?.archived || chat.current?.deleted ? (
            <div className="archived-notice">
              {chat.current.deleted
                ? "此对话在回收站中，恢复后可继续提问。"
                : "此对话已归档。"}
              <Button
                onClick={() =>
                  chat.edit(
                    chat.current.id,
                    chat.current.deleted
                      ? { deleted: false }
                      : { archived: false },
                  )
                }
              >
                恢复对话
              </Button>
            </div>
          ) : (
            <>
              <div className="composer-input">
                <Input.TextArea
                  aria-label="问题"
                  placeholder={
                    useKnowledge
                      ? "输入问题，基于公开文献查找依据…"
                      : "与本地模型交流、计算或整理文字…"
                  }
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  autoSize={{ minRows: 2, maxRows: 5 }}
                  maxLength={1500}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      send();
                    }
                  }}
                />
                <div className="composer-controls">
                  <div className="composer-options">
                    <label>
                      <Switch
                        aria-label="查知识库"
                        size="small"
                        checked={useKnowledge}
                        disabled={!chat.ready || chat.busy}
                        onChange={setUseKnowledge}
                      />
                      查知识库
                    </label>
                    {!documentScope && (
                      <Select
                        aria-label="问答资料方向"
                        value={domain}
                        disabled={!chat.ready || !useKnowledge || chat.busy}
                        onChange={setDomain}
                        options={[
                          { value: "", label: "全部设备方向" },
                          ...domains.map((d) => ({
                            value: d.key,
                            label: d.label,
                          })),
                        ]}
                      />
                    )}
                    <Tooltip title="补充已知设备、工况或监测结果">
                      <button
                        className="context-button"
                        aria-label="补充监测背景"
                        onClick={() => setBackgroundOpen(true)}
                      >
                        <Icon name="settings" size={16} />
                      </button>
                    </Tooltip>
                  </div>
                  {chat.busy ? (
                    <Button
                      className="stop-button"
                      onClick={chat.stop}
                      icon={<Icon name="stop" size={15} />}
                    >
                      停止生成
                    </Button>
                  ) : (
                    <Button
                      type="primary"
                      disabled={!chat.ready || chat.loading || !question.trim()}
                      onClick={() => send()}
                      icon={<Icon name="arrow" size={17} />}
                    >
                      发送
                    </Button>
                  )}
                </div>
              </div>
              <div className="composer-footnote">
                <span>
                  {useKnowledge
                    ? "基于资料回答，引用可回查原文"
                    : "普通对话，不查询知识库"}
                </span>
                <button
                  disabled={
                    !chat.ready || chat.loading || !question.trim() || chat.busy
                  }
                  onClick={() => {
                    setUseKnowledge(true);
                    send(question, { useKnowledge: true, generate: false });
                  }}
                >
                  仅检索原文
                </button>
                <span>Enter 发送</span>
              </div>
            </>
          )}
        </div>
      </section>
      {desktopSources && sourcesOpen && (
        <aside className="chat-evidence-panel">
          <PanelResizeHandle
            value={sourceWidth}
            onChange={(value) =>
              setSourceWidth(Math.round(Math.max(300, Math.min(520, value))))
            }
          />
          {sourcePanel()}
        </aside>
      )}
      <Drawer
        className="mobile-sources"
        title="引用与原文"
        open={sourcesOpen && !desktopSources}
        afterOpenChange={(open) => { if (open && chat.citation) setFocus((current) => ({ ...current })); }}
        onClose={() => setSourcesOpen(false)}
        width={460}
      >
        {sourcePanel("drawer-")}
      </Drawer>
      <Drawer
        className="mobile-conversations"
        title="对话记录"
        open={conversationsOpen && !desktopHistory}
        onClose={() => setConversationsOpen(false)}
        width={300}
      >
        {conversationRail}
      </Drawer>
      <Drawer
        title="补充监测背景"
        open={backgroundOpen}
        onClose={() => setBackgroundOpen(false)}
        width={480}
      >
        <p className="drawer-intro">
          仅填写已知信息。预测作为检索线索，不代表已确认故障。
        </p>
        <div className="context-fields">
          {[
            ["equipment", "已知设备"],
            ["condition", "已知工况"],
            ["file_id", "文件标识"],
            ["channel_id", "通道"],
            ["measurement_point", "测点"],
          ].map(([key, label]) => (
            <label key={key}>
              {label}
              <Input
                value={background[key] || ""}
                onChange={(e) =>
                  setBackground({ ...background, [key]: e.target.value })
                }
                placeholder="未知可留空"
              />
            </label>
          ))}
        </div>
        <Collapse
          ghost
          items={[
            {
              key: "facts",
              label: "结构化信号结果（可选）",
              children: (
                <Input.TextArea
                  aria-label="信号结果"
                  rows={7}
                  value={facts}
                  onChange={(e) => setFacts(e.target.value)}
                  placeholder='{"source":"分析模块","features":[],"predictions":[]}'
                />
              ),
            },
          ]}
        />
        <Button type="primary" onClick={() => setBackgroundOpen(false)}>
          完成
        </Button>
      </Drawer>
    </div>
  );
}
