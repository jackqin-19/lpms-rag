import React from "react";
import { Button, Input, Select, Table, Switch } from "antd";
import { categoryLabel, matchesCategory, stateNames, typeNames, langNames } from "../lib/catalog";
import Icon from "../components/Icon";
import DocumentWorkflow from "../components/DocumentWorkflow";
import { FileMark, InfoEmpty } from "../components/common";
const { TextArea } = Input;
export default function Library({
  domains, onCategories, readyOnly, changeScope, scopeDocs, totalCount, usableCount,
  domain,
  setDomain,
  status,
  search,
  setSearch,
  libraryState,
  setLibraryState,
  language,
  setLanguage,
  showHistory,
  setShowHistory,
  filtered,
  openDetail,
  setUploadOpen,
}) {
  const columns = [
    {
      title: "资料名称",
      width: 340,
      key: "title",
      render: (_, d) => (
        <button className="doc-title-cell" onClick={() => openDetail(d.id)}>
          <FileMark type={d.metadata.material_type} />
          <span>
            <strong>{d.title}</strong>
            <small>
              {d.version} <b>·</b> {d.filename}
            </small>
          </span>
        </button>
      ),
    },
    {
      title: "专业方向",
      key: "domain",
      width: 130,
      render: (_, d) => (
        <button className="category-edit" title="修改分类" aria-label={"修改分类：" + d.title}
          onClick={() => onCategories({ document: d })}>
          {categoryLabel(d.metadata, domains)} <Icon name="chevron" size={12} />
        </button>
      ),
    },
    {
      title: "语言 / 类型",
      key: "kind",
      width: 125,
      render: (_, d) => (
        <span className="cell-meta">
          {langNames[d.metadata.language] || "待登记"}
          <small>{typeNames[d.metadata.material_type] || "专业参考资料"}</small>
        </span>
      ),
    },
    {
      title: "问答可用范围",
      key: "availability",
      width: 240,
      render: (_, d) => {
        const ready = d.retrieval_readiness;
        const coverage = d.coverage?.mode === "selected" ? "仅收录选段" : d.coverage?.label || "处理范围未记录";
        return (
          <div className="unit-availability">
            {ready?.keyword_ready ? (
              <strong>可用于问答 · {coverage}</strong>
            ) : (
              <strong>{d.published ? "无可检索片段" : stateNames[d.status] || d.status} · {coverage}</strong>
            )}
            <small>
              {d.published ? `可检索 ${ready?.total_chunks ?? Math.max(0, d.chunks - (d.withheld_chunks || 0))} 段` : `已整理 ${d.chunks} 段`}
              {d.withheld_chunks > 0 && `，${d.published ? "另有" : "其中"} ${d.withheld_chunks} 段暂停`}
            </small>
          </div>
        );
      },
    },
    {
      title: "",
      key: "action",
      width: 68,
      render: (_, d) => (
        <Button
          type="text"
          aria-label={"查看" + d.title}
          icon={<Icon name="chevron" size={17} />}
          onClick={() => openDetail(d.id)}
        />
      ),
    },
  ];
  return (
    <section className="panel library-panel">
      <DocumentWorkflow />
      <div className="library-scope-summary">
        <div className="library-scope-controls" role="group" aria-label="资料范围">
          <button aria-pressed={!readyOnly} onClick={() => changeScope(false)}>全部资料 <b>{totalCount}</b></button>
          <button aria-pressed={readyOnly} onClick={() => changeScope(true)}>可用于问答 <b>{usableCount}</b></button>
        </div>
        <small>{readyOnly ? "已发布且有可检索片段" : `按资料去重 · ${status.pending_review} 个版本待检查`}</small>
      </div>
      <div className="library-tabs category-tabs">
        <button
          className={!domain ? "selected" : ""}
          onClick={() => setDomain("")}
        >
          全部方向
        </button>
        {[...domains, { key: "unassigned", label: "待分类" }].map((d) => (
          <button
            key={d.key}
            className={domain === d.key ? "selected" : ""}
            onClick={() => setDomain(d.key)}
          >
            {d.label}
            <span>
              {new Set(scopeDocs.filter((doc) => matchesCategory(doc.metadata, d.key)).map((doc) => showHistory ? doc.id : doc.source_id || doc.id)).size}
            </span>
          </button>
        ))}
      </div>
      <div className="library-toolbar">
        <Button icon={<Icon name="plus" size={14} />} onClick={() => onCategories({})}>新增分类</Button>
        <Input
          prefix={<Icon name="search" size={17} />}
          placeholder="搜索资料名称、公开号或文件名"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          allowClear
        />
        {!readyOnly && <Select
          value={libraryState}
          aria-label="资料状态"
          onChange={(value) => {
            setLibraryState(value);
            if (["superseded", "withdrawn"].includes(value))
              setShowHistory(true);
          }}
          options={[
            { value: "", label: "全部状态" },
            ...Object.entries(stateNames).map(([value, label]) => ({
              value,
              label,
            })),
          ]}
        />}
        <Select
          value={language}
          aria-label="正文语言"
          onChange={setLanguage}
          options={[
            { value: "", label: "全部语言" },
            { value: "zh", label: "中文" },
            { value: "en", label: "English" },
            { value: "bilingual", label: "中英双语" },
          ]}
        />
        {!readyOnly && <label className="history-switch">
          <Switch
            size="small"
            checked={showHistory}
            onChange={setShowHistory}
          />
          展开全部版本
        </label>}
      </div>
      <Table
        rowKey="id"
        columns={columns}
        dataSource={filtered}
        pagination={
          filtered.length > 12
            ? {
                pageSize: 12,
                showSizeChanger: false,
                showTotal: (total) => `当前筛选共 ${total} ${showHistory ? "个版本" : "份资料"}`,
              }
            : false
        }
        scroll={{ x: 850 }}
        locale={{
          emptyText: (
            <InfoEmpty
              title="当前筛选下没有资料"
              description="调整筛选，或导入对应领域的公开或已授权原文，核对后参与专业问答。"
              action={
                <Button
                  onClick={() => {
                    setUploadOpen(true);
                  }}
                >
                  导入第一份资料
                </Button>
              }
            />
          ),
        }}
      />
      <div className="table-footer">
        <span>{filtered.length} {showHistory ? "个资料版本" : "份资料"} · 原件和历史版本可追溯</span>
        <span>
          <i className="tiny-dot" />
          仅已发布版本参与检索
        </span>
      </div>
    </section>
  );
}
