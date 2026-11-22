import useChat from "./useChat";
import ReviewModal from "../components/ReviewModal";
import SourceDrawer from "../components/SourceDrawer";
import ImportDrawer from "../components/ImportDrawer";
import MetadataEditor from "../components/MetadataEditor";
import React, { useEffect, useRef, useState } from "react";
import { App as AntApp } from "antd";
import { Button, Input, Form, Spin, Alert, Tooltip } from "antd";
import CategoryDialog from "../components/CategoryDialog";
import { domains as presets, categoryKeys, matchesCategory } from "../lib/catalog";
import Icon from "../components/Icon";

const { TextArea } = Input;
import { api, setCsrf } from "../lib/api";
const Overview = React.lazy(() => import("../pages/Overview"));
const Library = React.lazy(() => import("../pages/Library"));
const Ask = React.lazy(() => import("../pages/Ask"));
const Tasks = React.lazy(() => import("../pages/Tasks"));
const Retrieval = React.lazy(() => import("../pages/Retrieval"));
const Settings = React.lazy(() => import("../pages/Settings"));
export default function Workspace() {
  const { message, modal } = AntApp.useApp();
  const normalizePage = () => {
    const target = location.hash.slice(2).split("?")[0];
    return ["overview", "ask", "library", "retrieval", "tasks", "settings"].includes(target) ? target : "ask";
  };
  const [page, setPage] = useState(normalizePage);
  const [status, setStatus] = useState(null);
  const [docs, setDocs] = useState([]);
  const domains = (status?.directions || presets).map((d) => ({ ...d, icon: presets.find((p) => p.key === d.key)?.icon || "grid" }));
  const [categoryDialog, setCategoryDialog] = useState(null);
  const [jobs, setJobs] = useState([]);
  const readTaskId = () => location.hash.startsWith("#/tasks?")
    ? new window.URLSearchParams(location.hash.split("?")[1]).get("id") || "" : "";
  const [trackedId, setTrackedId] = useState(readTaskId);
  const [error, setError] = useState("");
  const [domain, setDomain] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMode, setUploadMode] = useState("new");
  const [uploadTarget, setUploadTarget] = useState("");
  const [editingDocument, setEditingDocument] = useState(null);
  const [savingMetadata, setSavingMetadata] = useState(false);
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
  const detailSequence = useRef(0);
  const [ready, setReady] = useState(false);
  const chat = useChat(ready);
  const [search, setSearch] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const [readyOnly, setReadyOnly] = useState(false);
  const [libraryState, setLibraryState] = useState("");
  const [language, setLanguage] = useState("");
  const navigate = (target) => {
    location.hash = "/" + target + (target === "tasks" && trackedId ? "?id=" + encodeURIComponent(trackedId) : "");
    setPage(target);
  };
  const trackImport = (task) => {
    setTrackedId(task.id);
    setJobs((previous) => [task, ...previous.filter((item) => item.id !== task.id)]);
    location.hash = "/tasks?id=" + encodeURIComponent(task.id);
    setPage("tasks");
  };
  const load = async () => {
    const [s, d, j] = await Promise.all([
      api("status"),
      api("documents"),
      api("tasks"),
    ]);
    setStatus(s);
    setDocs(d);
    setDetail((current) => {
      const latest =
        current?.metadata && d.find((item) => item.id === current.id);
      return latest
        ? {
            ...current,
            ...latest,
            body: current.body,
            reading_blocks: current.reading_blocks,
            processing: current.processing,
          }
        : current;
    });
    setJobs(j);
    setError("");
  };
  const openImport = () => {
    setUploadMode("new");
    setUploadTarget("");
    setFiles([]);
    uploadForm.resetFields();
    setUploadOpen(true);
  };
  const chooseUploadTarget = (sourceId, selected = null) => {
    const source = selected || docs.find((item) => item.source_id === sourceId);
    setUploadTarget(sourceId || "");
    uploadForm.resetFields();
    if (source)
      uploadForm.setFieldsValue({
        title: source.title,
        domains: categoryKeys(source.metadata),
        language: source.metadata.language,
        material_type: source.metadata.material_type,
      });
  };
  const uploadVersion = (source) => {
    setFiles([]);
    setUploadMode("update");
    chooseUploadTarget(source.source_id, source);
    setUploadOpen(true);
  };
  const changeUploadMode = (value) => {
    setUploadMode(value);
    setUploadTarget("");
    uploadForm.resetFields();
  };
  useEffect(() => {
    api("bootstrap")
      .then((b) => {
        setCsrf(b.csrf_token);
        return load().then(() => setReady(true));
      })
      .catch((e) => setError(e.message));
    const f = () => {
      const target = normalizePage();
      setPage(target);
      if (target === "tasks") setTrackedId(readTaskId());
    };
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
      if (!files[0]) return message.warning("请先选择资料原件");
      if (uploadMode === "update" && !uploadTarget)
        return message.warning("请选择要更新的已有资料");
      const v = await uploadForm.validateFields();
      setUploading(true);
      const data = new FormData();
      data.append("file", files[0]);
      data.append("title", v.title || "");
      data.append("version", v.version);
      data.append("equipment", v.equipment || "*");
      data.append("condition", v.condition || "*");
      if (uploadMode === "update") data.append("source_id", uploadTarget);
      else data.append("new_source", "true");
      data.append(
        "metadata",
        JSON.stringify({
          source_kind:
            v.material_type === "case_report"
              ? "case_report"
              : v.material_type === "standard"
                ? "standard"
                : "research",
          domains: v.domains || [],
          language: v.language,
          material_type: v.material_type,
          access_status: v.access_status,
          source_url: v.source_url || "",
          publisher: v.publisher || "",
          scope: v.scope || "",
          usage_note: v.usage_note || "",
        }),
      );
      const task = await api("ingest", data);
      message.success("原件已接收，资料正在后台整理");
      setUploadOpen(false);
      detailSequence.current++;
      setDetail(null);
      setFiles([]);
      uploadForm.resetFields();
      trackImport(task);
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
      const result = await api("publish", {
        document_id: detail.id,
        reviewed: true,
        acknowledge_warnings: v.acknowledge,
        count_as_qualified: !!v.qualified,
        review_note: v.note || "",
      });
      message.success(
        result.index_task_id
          ? "资料已启用，后台正在准备语义检索"
          : "检查记录已保存",
      );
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
      title: "停用这份资料的当前版本？",
      content: (
        <div>
          <p>
            停用后，问答不再使用此版本；旧版本不会自动恢复。原件和历史记录保留，可重新检查后启用。
          </p>
          <TextArea
            rows={3}
            placeholder="请说明停用原因"
            onChange={(e) => (reason = e.target.value)}
          />
        </div>
      ),
      okText: "确认停用",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        if (!reason.trim()) {
          message.error("请填写撤回原因");
          throw Error();
        }
        await api("withdraw", { document_id: detail.id, reason });
        message.success("已停用，此版本不再参与检索");
        await openDetail(detail.id);
        await load();
      },
    });
  };
  const reindex = async () => {
    try {
      await api("reindex", {});
      message.success("已提交语义检索准备任务，可在处理任务中查看");
      navigate("tasks");
      await load();
    } catch (e) {
      message.error(e.message);
    }
  };
  const prepareDocument = async (id) => {
    try {
      await api("reindex", { document_id: id });
      message.success("此版本已排队准备语义检索");
      await load();
    } catch (error) {
      message.error(error.message);
    }
  };
  const saveMetadata = async (values) => {
    try {
      setSavingMetadata(true);
      const result = await api(
        `document/${editingDocument.id}/metadata`,
        values,
      );
      setEditingDocument(null);
      message.success(
        result.unchanged
          ? "登记信息没有变化"
          : "已保存待检查版本，原启用版本继续使用",
      );
      await openDetail(result.id);
      await load();
    } catch (error) {
      message.error(error.message);
    } finally {
      setSavingMetadata(false);
    }
  };
  const retryIngest = async (task) => {
    try {
      const result = await api(`task/${task.id}/retry`, {});
      trackImport(result);
      message.success(
        result.status === "completed"
          ? "已有重试结果，可直接查看"
          : "已使用留存原件重新排队，无需重新填写信息",
      );
      await load();
    } catch (error) {
      message.error(error.message);
    }
  };
  const questionDocument = (document) => {
    if (!chat.ready || chat.busy) {
      message.info("请先等待或停止当前回答，再开始本文献试问");
      return;
    }
    chat.fresh({ documentScope: { id: document.id, title: document.title, version: document.version } });
    detailSequence.current++;
    setDetail(null);
    navigate("ask");
  };
  const currentDocs = docs.filter((d) =>
    ["draft", "published"].includes(d.status),
  );
  // The API returns newest revisions first. Keep inactive-only sources accessible.
  const sourceKey = (doc) => doc.source_id || doc.id;
  const currentIds = new Set(currentDocs.map(sourceKey));
  const newestBySource = new Map();
  for (const doc of docs) {
    if (!newestBySource.has(sourceKey(doc))) newestBySource.set(sourceKey(doc), doc);
  }
  const usableDocs = docs.filter((doc) => doc.retrieval_readiness?.keyword_ready);
  const candidates = readyOnly ? usableDocs : showHistory ? docs : [
    ...currentDocs, ...[...newestBySource.values()].filter((doc) => !currentIds.has(sourceKey(doc))),
  ];
  const matching = candidates.filter(
    (d) =>
      matchesCategory(d.metadata, domain) &&
      (!libraryState || d.status === libraryState) &&
      (!language ||
        d.metadata.language === language ||
        (["zh", "en"].includes(language) &&
          d.metadata.language === "bilingual")) &&
      (!search ||
        (d.title + " " + d.version + " " + d.filename)
          .toLowerCase()
          .includes(search.toLowerCase())),
  );

  const seenSources = new Set();
  const filtered = showHistory ? matching : matching.filter((doc) => {
    const key = sourceKey(doc);
    if (seenSources.has(key)) return false;
    seenSources.add(key);
    return true;
  });
  const changeLibraryScope = (ready) => {
    setReadyOnly(ready);
    setLibraryState("");
    setShowHistory(false);
    setDomain("");
    setLanguage("");
    setSearch("");
  };
  const pageTitles = {
    overview: ["工作台", "资料概况与常用操作"],
    ask: ["智能问答", "基于公开文献的专业问答"],
    library: ["知识文献", "检索、查看与管理公开资料"],
    retrieval: ["检索测试", "直接检查问题与原文的匹配结果"],
    tasks: ["处理任务", "资料解析与索引更新记录"],
    settings: ["模型与连接", "独立配置回答模型与向量模型"],
  };
  return (
    <div className={"workspace shell-" + page}>
      <aside className="sidebar">
        <a className="brand" href="#/ask" aria-label="知据智能问答">
          <span className="brand-logo">
            <span />
            <span />
            <span />
          </span>
          <span>
            知据<small>核电设备知识助手</small>
          </span>
        </a>
        <div className="nav-caption">工作空间</div>
        <nav>
          {[
            ["ask", "chat", "智能问答"],
            ["overview", "home", "工作台"],
            ["library", "book", "知识文献"],
            ["retrieval", "search", "检索测试"],
            ["tasks", "tasks", "处理任务"],
          ].map(([key, icon, label]) => (
            <button
              key={key}
              aria-label={label}
              aria-current={page === key ? "page" : undefined}
              className={page === key ? "active" : ""}
              onClick={() => navigate(key)}
            >
              <Icon name={icon} size={18} />
              <span>{label}</span>
              {key === "tasks" &&
                jobs.some((j) => ["queued", "running"].includes(j.status)) && (
                  <i className="nav-dot" />
                )}
            </button>
          ))}
        </nav>
        <div className="sidebar-scope">
          <span className="nav-caption">可检索文献范围</span>
          {domains.map((d) => (
            <button
              key={d.key}
              onClick={() => {
                changeLibraryScope(true);
                setDomain(d.key);
                navigate("library");
              }}
            >
              <span className={"mini-square " + d.key} />
              <span>{d.label}</span>
              <small>
                {usableDocs.filter((doc) => matchesCategory(doc.metadata, d.key)).length}
              </small>
            </button>
          ))}
        </div>
        <div className="sidebar-bottom">
          <button
            className={page === "settings" ? "active" : ""}
            aria-label="模型与连接"
            onClick={() => navigate("settings")}
          >
            <Icon name="settings" size={18} />
            <span>模型与连接</span>
          </button>
          <div className="local-status">
            <span className={status && !error ? "online-dot" : "offline-dot"} />
            <div>
              {error ? "服务连接中断" : status ? "本地服务已连接" : "正在连接"}
              <small>公开文献参考库 · v0.4</small>
            </div>
          </div>
        </div>
      </aside>
      <section className="main-shell">
        <header className="topbar">
          <div className="breadcrumbs">
            核电设备知识平台<span>/</span>
            <b>{pageTitles[page]?.[0]}</b>
          </div>
          <div className="topbar-right">
            <span>{status?.llm_model || "本地模型"}</span>
            <span className="local-pill">
              <Icon name="shield" size={13} />
              本地运行
            </span>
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
                    load()
                      .then(() => setReady(true))
                      .catch((e) => setError(e.message))
                  }
                >
                  重新连接
                </Button>
              }
            />
          )}
          {page !== "ask" && (
            <div className="page-heading">
              <div>
                <h1>{pageTitles[page]?.[0]}</h1>
                <p>{pageTitles[page]?.[1]}</p>
              </div>
              <div className="page-heading-actions">
                {page === "library" && status && (
                  <>
                    <Tooltip title="通常无需点击。启用新资料会自动准备；准备失败后可在这里重新提交。">
                      <Button
                        onClick={reindex}
                        icon={<Icon name="refresh" size={15} />}
                      >
                        重新准备检索
                      </Button>
                    </Tooltip>
                    <Button
                      type="primary"
                      icon={<Icon name="plus" size={15} />}
                      onClick={openImport}
                    >
                      导入资料
                    </Button>
                  </>
                )}
                {page === "overview" && (
                  <Button type="primary" onClick={() => navigate("ask")}>
                    开始问答 <Icon name="arrow" size={16} />
                  </Button>
                )}
              </div>
            </div>
          )}
          {!status && !error && page !== "ask" && (
            <div className="page-loading">
              <Spin />
              <span>读取工作区…</span>
            </div>
          )}
          <React.Suspense
            fallback={
              <div className="page-loading">
                <Spin />
              </div>
            }
          >
            {page === "ask" && (
              <Ask domains={domains}
                chat={chat}
                status={status}
                openDetail={openDetail}
                documents={docs}
              />
            )}
            {page === "overview" && status && (
              <Overview domains={domains}
                status={status}
                currentDocs={currentDocs}
                jobs={jobs}
                navigate={navigate}
                setDomain={(key) => { changeLibraryScope(false); setLibraryState("published"); setDomain(key); }}
                openDetail={openDetail}
              />
            )}
            {page === "library" && status && (
              <Library domains={domains} onCategories={setCategoryDialog}
                readyOnly={readyOnly}
                changeScope={changeLibraryScope}
                scopeDocs={candidates}
                totalCount={newestBySource.size}
                usableCount={usableDocs.length}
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
                setUploadOpen={openImport}
              />
            )}
            {page === "retrieval" && status && (
              <Retrieval domains={domains} openDetail={openDetail} />
            )}
            {page === "tasks" && status && (
              <Tasks
                status={status}
                jobs={jobs}
                trackedId={trackedId}
                load={load}
                openDetail={openDetail}
                setUploadOpen={openImport}
                retryIngest={retryIngest}
              />
            )}
            {page === "settings" && status && <Settings status={status} />}
          </React.Suspense>
          {page !== "ask" && (
            <footer className="page-footer">
              <span>公开文献知识库 · 原件与版本可追溯</span>
              <span>资料检索与模型回答分别保留</span>
            </footer>
          )}
        </main>
      </section>
      <ImportDrawer domains={domains}
        uploadOpen={uploadOpen}
        uploading={uploading}
        setUploadOpen={setUploadOpen}
        importFile={importFile}
        files={files}
        setFiles={setFiles}
        message={message}
        uploadForm={uploadForm}
        documents={docs}
        uploadMode={uploadMode}
        uploadTarget={uploadTarget}
        changeUploadMode={changeUploadMode}
        chooseUploadTarget={chooseUploadTarget}
      />
      <SourceDrawer domains={domains} onCategories={setCategoryDialog}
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
        onUploadVersion={uploadVersion}
        onPrepareRetrieval={prepareDocument}
        onEditMetadata={setEditingDocument}
        onQuestionDocument={questionDocument}
      />
      {categoryDialog && <CategoryDialog
        document={categoryDialog.document} domains={domains}
        onCancel={() => setCategoryDialog(null)}
        onSaved={async () => {
          setCategoryDialog(null);
          await load();
          if (categoryDialog.document && detail?.id === categoryDialog.document.id) await openDetail(detail.id);
        }}
      />}
      <MetadataEditor
        document={editingDocument}
        open={!!editingDocument}
        onCancel={() => setEditingDocument(null)}
        onSave={saveMetadata}
        saving={savingMetadata}
      />
      <ReviewModal
        reviewOpen={reviewOpen}
        setReviewOpen={setReviewOpen}
        reviewing={reviewing}
        publish={publish}
        reviewForm={reviewForm}
        detail={detail}
      />
    </div>
  );
}
