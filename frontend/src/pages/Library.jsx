import React from "react";
import { Button, Input, Select, Table, Switch } from "antd";
import { domains, stateNames, typeNames, langNames } from "../lib/catalog";
import Icon from "../components/Icon";
import { StatusTag, FileMark, InfoEmpty } from "../components/common";
const { TextArea } = Input;
export default function Library({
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
  uploadForm,
  setUploadOpen,
}) {
  const columns = [
    {
      title: "资料名称",
      width: 420,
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
        <span className="domain-label">
          {domains.find((x) => x.key === d.metadata.domain)?.label || "待归类"}
        </span>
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
      title: "知识单元",
      dataIndex: "chunks",
      width: 105,
      render: (n) => <span className="number">{n}</span>,
    },
    {
      title: "状态",
      key: "status",
      width: 110,
      render: (_, d) => <StatusTag status={d.status} />,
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
      <div className="library-tabs">
        <button
          className={!domain ? "selected" : ""}
          onClick={() => setDomain("")}
        >
          全部资料 <span>{status?.documents || 0}</span>
        </button>
        {domains.map((d) => (
          <button
            key={d.key}
            className={domain === d.key ? "selected" : ""}
            onClick={() => setDomain(d.key)}
          >
            {d.label}
            <span>
              {status?.directions.find((x) => x.key === d.key)?.documents || 0}
            </span>
          </button>
        ))}
      </div>
      <div className="library-toolbar">
        <Input
          prefix={<Icon name="search" size={17} />}
          placeholder="搜索资料名称、公开号或文件名"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          allowClear
        />
        <Select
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
        />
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
        <label className="history-switch">
          <Switch
            size="small"
            checked={showHistory}
            onChange={setShowHistory}
          />
          版本历史
        </label>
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
                showTotal: (total) => `共 ${total} 份资料`,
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
                    uploadForm.setFieldValue("domain", domain || "loose_parts");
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
        <span>{filtered.length} 个资料版本 · 原件和历史版本可追溯</span>
        <span>
          <i className="tiny-dot" />
          仅已发布版本参与检索
        </span>
      </div>
    </section>
  );
}
