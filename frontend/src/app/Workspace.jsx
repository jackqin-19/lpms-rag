import ReviewModal from "../components/ReviewModal";
import SourceDrawer from "../components/SourceDrawer";
import ImportDrawer from "../components/ImportDrawer";
import React, { useEffect, useRef, useState } from "react";
import { App as AntApp } from "antd";
import { Button, Input, Form, Spin, Alert } from "antd";
import { domains } from "../lib/catalog";
import Icon from "../components/Icon";

const { TextArea } = Input;
import { api, setCsrf } from "../lib/api";
const Overview = React.lazy(() => import("../pages/Overview"));
const Library = React.lazy(() => import("../pages/Library"));
const Ask = React.lazy(() => import("../pages/Ask"));
const Tasks = React.lazy(() => import("../pages/Tasks"));
const Settings = React.lazy(() => import("../pages/Settings"));
export default function Workspace() {
  const { message, modal } = AntApp.useApp();
  const normalizePage = () =>
    ["overview", "ask", "library", "tasks", "settings"].includes(
      location.hash.slice(2),
    )
      ? location.hash.slice(2)
      : "overview";
  const [page, setPage] = useState(normalizePage);
  const [status, setStatus] = useState(null);
  const [docs, setDocs] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState("");
  const [domain, setDomain] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [detail, setDetail] = useState(null);
  const [detailUnits, setDetailUnits] = useState([]);
  const [history, setHistory] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [files, setFiles] = useState([]);
  const [uploadForm] = Form.useForm();
  const [reviewForm] = Form.useForm();
  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const askSequence = useRef(0);
  const detailSequence = useRef(0);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [asking, setAsking] = useState(false);
  const [useKnowledge, setUseKnowledge] = useState(true);
  const [retrievalOnly, setRetrievalOnly] = useState(false);
  const [askDomain, setAskDomain] = useState("");
  const [recent, setRecent] = useState([]);
  const [context, setContext] = useState({});
  const [facts, setFacts] = useState("");
  const [activeCitation, setActiveCitation] = useState("");
  const [search, setSearch] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const [libraryState, setLibraryState] = useState("");
  const [language, setLanguage] = useState("");
  const navigate = (target) => {
    location.hash = "/" + target;
    setPage(target);
  };
  const load = async () => {
    const [s, d, j] = await Promise.all([
      api("status"),
      api("documents"),
      api("tasks"),
    ]);
    setStatus(s);
    setDocs(d);
    setJobs(j);
    setError("");
  };
  useEffect(() => {
    api("bootstrap")
      .then((b) => {
        setCsrf(b.csrf_token);
        return load();
      })
      .catch((e) => setError(e.message));
    const f = () => setPage(normalizePage());
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  useEffect(() => {
    const id = setInterval(
      () => load().catch((e) => setError(e.message)),
      5000,
    );
    return () => clearInterval(id);
  }, []);
  const openDetail = async (id) => {
    const sequence = ++detailSequence.current;
    setLoadingDetail(true);
    setDetail({ id, title: "正在读取资料…" });
    try {
      const [d, u, h] = await Promise.all([
        api("document/" + id),
        api("document/" + id + "/units"),
        api("document/" + id + "/history"),
      ]);
      if (sequence !== detailSequence.current) return;
      setDetail(d);
      setDetailUnits(u);
      setHistory(h);
    } catch (e) {
      if (sequence !== detailSequence.current) return;
      message.error(e.message);
      setDetail(null);
    } finally {
      if (sequence === detailSequence.current) setLoadingDetail(false);
    }
  };
  const importFile = async () => {
    try {
      const v = await uploadForm.validateFields();
      if (!files[0]) return message.warning("请先选择资料原件");
      setUploading(true);
      const data = new FormData();
      data.append("file", files[0]);
      data.append("title", v.title || "");
      data.append("version", v.version);
      data.append("equipment", v.equipment || "*");
      data.append("condition", v.condition || "*");
      data.append(
        "metadata",
        JSON.stringify({
          source_kind:
            v.material_type === "case_report"
              ? "case_report"
              : v.material_type === "standard"
                ? "standard"
                : "research",
          domain: v.domain,
          language: v.language,
          material_type: v.material_type,
          access_status: v.access_status,
          source_url: v.source_url || "",
          publisher: v.publisher || "",
          scope: v.scope || "",
          usage_note: v.usage_note || "",
        }),
      );
      await api("ingest", data);
      message.success("原件已接收，资料正在后台整理");
      setUploadOpen(false);
      setFiles([]);
      uploadForm.resetFields();
      navigate("tasks");
      await load();
    } catch (e) {
      if (e.message) message.error(e.message);
    } finally {
      setUploading(false);
    }
  };
  const publish = async () => {
    try {
      const v = await reviewForm.validateFields();
      setReviewing(true);
      await api("publish", {
        document_id: detail.id,
        reviewed: true,
        acknowledge_warnings: v.acknowledge,
        count_as_qualified: !!v.qualified,
        review_note: v.note || "",
      });
      message.success("核对记录已保存，该版本已发布");
      setReviewOpen(false);
      await openDetail(detail.id);
      await load();
    } catch (e) {
      if (e.message) message.error(e.message);
    } finally {
      setReviewing(false);
    }
  };
  const withdraw = () => {
    let reason = "";
    modal.confirm({
      title: "撤回该版本",
      content: (
        <div>
          <p>撤回后停止参与检索，版本历史与原件保留。</p>
          <TextArea
            rows={3}
            placeholder="请说明撤回原因"
            onChange={(e) => (reason = e.target.value)}
          />
        </div>
      ),
      okText: "确认撤回",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        if (!reason.trim()) {
          message.error("请填写撤回原因");
          throw Error();
        }
        await api("withdraw", { document_id: detail.id, reason });
        message.success("已撤回");
        await openDetail(detail.id);
        await load();
      },
    });
  };
  const reindex = async () => {
    try {
      await api("reindex", {});
      message.success("已提交索引更新任务");
      navigate("tasks");
      await load();
    } catch (e) {
      message.error(e.message);
    }
  };
  const ask = async (q = question, topic = askDomain, options = {}) => {
    if (!q.trim() || asking) return;
    const searchEnabled = options.useKnowledge ?? useKnowledge;
    const onlyRetrieve = options.retrievalOnly === true;
    const sequence = ++askSequence.current;
    setAsking(true);
    setRetrievalOnly(onlyRetrieve);
    setUseKnowledge(onlyRetrieve || searchEnabled);
    setQuestion(q);
    setAskDomain(topic);
    setAnswer(null);
    setActiveCitation("");
    navigate("ask");
    try {
      let signal = {};
      if (facts.trim()) signal = JSON.parse(facts);
      const data = await api("ask", {
        question: q,
        generate: !onlyRetrieve,
        use_knowledge: onlyRetrieve || searchEnabled,
        knowledge_filters: { domain: topic },
        known_conditions: {
          equipment: context.equipment || "",
          condition: context.condition || "",
        },
        business_context: {
          file_id: context.file_id || "",
          channel_id: context.channel_id || "",
          measurement_point: context.measurement_point || "",
        },
        signal_facts: signal,
      });
      if (sequence !== askSequence.current) return;
      setAnswer(data);
      setRecent((items) =>
        [
          {
            question: q,
            result: data,
            domain: topic,
            useKnowledge: onlyRetrieve || searchEnabled,
          },
          ...items,
        ].slice(0, 8),
      );
    } catch (e) {
      message.error(
        e instanceof SyntaxError ? "监测结果需要有效的JSON格式" : e.message,
      );
    } finally {
      if (sequence === askSequence.current) setAsking(false);
    }
  };
  const focusCitation = (citation) => {
    setActiveCitation(citation);
    document
      .getElementById("evidence-" + citation)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const answerText = (text, allowCitations = true) =>
    text.split(/(\[E\d+\])/g).map((part, i) =>
      allowCitations && /^\[E\d+\]$/.test(part) ? (
        <button
          className="inline-citation"
          key={i}
          onClick={() => focusCitation(part.slice(1, -1))}
        >
          {part}
        </button>
      ) : (
        <React.Fragment key={i}>{part.replace(/\*\*/g, "")}</React.Fragment>
      ),
    );
  const currentDocs = docs.filter((d) =>
    ["draft", "published"].includes(d.status),
  );
  const filtered = docs.filter(
    (d) =>
      (showHistory || ["draft", "published"].includes(d.status)) &&
      (!domain || d.metadata.domain === domain) &&
      (!libraryState || d.status === libraryState) &&
      (!language || d.metadata.language === language) &&
      (!search ||
        (d.title + " " + d.version + " " + d.filename)
          .toLowerCase()
          .includes(search.toLowerCase())),
  );
  const pageTitles = {
    overview: ["工作区概览", "从专业资料到有出处的回答"],
    ask: ["专业问答", "正常交流，或开启知识库查阅专业依据"],
    library: ["文献资源", "让每份专业资料都可管理、可追溯"],
    tasks: ["处理任务", "资料整理与索引更新的处理记录"],
    settings: ["系统连接", "模型与数据服务，各司其职"],
  };
  const evidence = answer?.evidence || [];
  return (
    <div className="workspace">
      <aside className="sidebar">
        <a className="brand" href="#/overview" aria-label="知据工作区概览">
          <span className="brand-logo">
            <span />
            <span />
            <span />
          </span>
          <span>
            知据<small>KNOWLEDGE HUB</small>
          </span>
        </a>
        <div className="workspace-label">
          <span className="workspace-dot" />
          一回路设备知识平台<small>RESEARCH WORKSPACE</small>
        </div>
        <div className="nav-caption">工作空间</div>
        <nav>
          {[
            ["overview", "home", "工作区概览"],
            ["ask", "search", "专业问答"],
            ["library", "book", "文献资源"],
            ["tasks", "tasks", "处理任务"],
          ].map(([key, icon, label]) => (
            <button
              key={key}
              aria-label={label}
              title={label}
              aria-current={page === key ? "page" : undefined}
              className={page === key ? "active" : ""}
              onClick={() => navigate(key)}
            >
              <Icon name={icon} />
              <span>{label}</span>
              {key === "library" && status && <em>{status.documents}</em>}
              {key === "tasks" &&
                jobs.some((j) => ["queued", "running"].includes(j.status)) && (
                  <i className="nav-dot" />
                )}
            </button>
          ))}
        </nav>
        <div className="nav-caption direction-caption">专业资料方向</div>
        <div className="sidebar-domains">
          {domains.map((d) => (
            <button
              key={d.key}
              onClick={() => {
                setDomain(d.key);
                navigate("library");
              }}
            >
              <span className={"mini-square " + d.key} />
              {d.label}
              <span>
                {status?.directions.find((x) => x.key === d.key)?.documents ||
                  0}
              </span>
            </button>
          ))}
        </div>
        <div className="sidebar-bottom">
          <button
            className={page === "settings" ? "active" : ""}
            aria-label="系统连接"
            title="系统连接"
            onClick={() => navigate("settings")}
          >
            <Icon name="settings" />
            <span>系统连接</span>
          </button>
          <div className="local-status">
            <span className={status && !error ? "online-dot" : "offline-dot"} />
            <div>
              {error
                ? "本地服务连接中断"
                : status
                  ? "本地服务已连接"
                  : "正在连接本地服务"}
              <small>数据留在本机 · 原文可追溯</small>
            </div>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumbs">
            知识工作空间 <span>/</span>{" "}
            <b>{pageTitles[page]?.[0] || "工作区概览"}</b>
          </div>
          <div className="topbar-right">
            <span className="local-pill">
              <Icon name="shield" size={14} />
              本地工作区
            </span>
            <span className="avatar">研</span>
          </div>
        </header>
        <main className={"page-content page-" + page}>
          {error && (
            <Alert
              type="error"
              showIcon
              title="本地服务暂未连接"
              description={error}
              action={
                <Button
                  onClick={() =>
                    api("bootstrap")
                      .then((b) => {
                        setCsrf(b.csrf_token);
                        return load();
                      })
                      .catch((e) => setError(e.message))
                  }
                >
                  重新连接
                </Button>
              }
            />
          )}
          <div className="page-heading">
            <div>
              <div className="eyebrow">
                {
                  {
                    overview: "WORKSPACE OVERVIEW",
                    ask: "EVIDENCE-BASED RESEARCH",
                    library: "DOCUMENT LIBRARY",
                    tasks: "PROCESSING CENTER",
                    settings: "SYSTEM CONNECTIONS",
                  }[page]
                }
              </div>
              <h1>{pageTitles[page]?.[0]}</h1>
              <p>{pageTitles[page]?.[1]}</p>
            </div>
            <div className="page-heading-actions">
              {page === "library" ? (
                <Button
                  onClick={reindex}
                  icon={<Icon name="refresh" size={16} />}
                >
                  更新索引
                </Button>
              ) : null}
              {page !== "settings" && page !== "ask" && (
                <Button
                  type="primary"
                  icon={<Icon name="plus" size={17} />}
                  onClick={() => setUploadOpen(true)}
                >
                  导入专业资料
                </Button>
              )}
            </div>
          </div>
          {!status && !error ? (
            <div className="page-loading">
              <Spin />
              <p>正在读取工作区…</p>
            </div>
          ) : null}
          <React.Suspense
            fallback={
              <div className="page-loading">
                <Spin />
              </div>
            }
          >
            {page === "overview" && status && (
              <Overview
                status={status}
                currentDocs={currentDocs}
                navigate={navigate}
                setDomain={setDomain}
                openDetail={openDetail}
              />
            )}
            {page === "library" && (
              <Library
                domain={domain}
                setDomain={setDomain}
                status={status}
                search={search}
                setSearch={setSearch}
                libraryState={libraryState}
                setLibraryState={setLibraryState}
                language={language}
                setLanguage={setLanguage}
                showHistory={showHistory}
                setShowHistory={setShowHistory}
                filtered={filtered}
                openDetail={openDetail}
                uploadForm={uploadForm}
                setUploadOpen={setUploadOpen}
              />
            )}
            {page === "ask" && (
              <Ask
                openDetail={openDetail}
                askDomain={askDomain}
                setAskDomain={setAskDomain}
                question={question}
                setQuestion={setQuestion}
                context={context}
                setContext={setContext}
                facts={facts}
                setFacts={setFacts}
                useKnowledge={useKnowledge}
                setUseKnowledge={setUseKnowledge}
                retrievalOnly={retrievalOnly}
                asking={asking}
                ask={ask}
                answer={answer}
                answerText={answerText}
                evidence={evidence}
                activeCitation={activeCitation}
                recent={recent}
                setAnswer={setAnswer}
              />
            )}
            {page === "tasks" && (
              <Tasks
                status={status}
                jobs={jobs}
                load={load}
                openDetail={openDetail}
                setUploadOpen={setUploadOpen}
              />
            )}
            {page === "settings" && status && <Settings status={status} />}
          </React.Suspense>
          <footer className="page-footer">
            <span>知据 · 专业资料支撑有出处的回答</span>
            <span>
              公开资料参考 <i>·</i> 原件与版本可追溯
            </span>
          </footer>
        </main>
      </div>
      <ImportDrawer
        uploadOpen={uploadOpen}
        uploading={uploading}
        setUploadOpen={setUploadOpen}
        importFile={importFile}
        files={files}
        setFiles={setFiles}
        message={message}
        uploadForm={uploadForm}
      />
      <SourceDrawer
        detail={detail}
        setDetail={setDetail}
        loadingDetail={loadingDetail}
        detailUnits={detailUnits}
        history={history}
        openDetail={openDetail}
        withdraw={withdraw}
        reviewForm={reviewForm}
        setReviewOpen={setReviewOpen}
        detailSequence={detailSequence}
      />
      <ReviewModal
        reviewOpen={reviewOpen}
        setReviewOpen={setReviewOpen}
        reviewing={reviewing}
        publish={publish}
        reviewForm={reviewForm}
      />
    </div>
  );
}
