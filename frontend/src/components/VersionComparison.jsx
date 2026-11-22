import React, { useEffect, useState } from "react";
import { Alert, Empty, Pagination, Select, Spin, Tag } from "antd";
import { api } from "../lib/api";
import { date, langNames, typeNames } from "../lib/catalog";

const fieldNames = {
  title: "资料名称",
  version: "版本标识",
  equipment: "适用设备",
  condition: "适用工况",
  filename: "原文件名",
  domain: "专业方向",
  domains: "设备与监测方向",
  language: "正文语言",
  material_type: "资料类型",
  source_url: "来源链接",
  publisher: "发布单位 / 作者",
  scope: "适用范围",
  usage_note: "使用说明",
  access_status: "使用范围",
};
const kinds = {
  changed: "正文变化",
  added: "新增片段",
  removed: "删除片段",
  availability_changed: "检索状态变化",
};
const displayValue = (field, value, domains) =>
  ({
    domains: Array.isArray(value) && (value.map((key) => domains.find((item) => item.key === key)?.label || key).join("、") || "待分类"),
    domain: domains.find((item) => item.key === value)?.label,
    language: langNames[value],
    material_type: typeNames[value],
    access_status: {
      publicly_available: "公开可获取",
      authorized: "已获准使用",
      unconfirmed: "使用范围待核对",
    }[value],
  })[field] ||
  String(value ?? "") ||
  "未填写";
export default function VersionComparison({ document, versions = [], domains }) {
  const [base, setBase] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const candidates = versions.filter((version) => version.id !== document.id);
  useEffect(() => {
    const index = versions.findIndex((version) => version.id === document.id);
    setBase(versions[index + 1]?.id || candidates[0]?.id || "");
    setPage(1);
    setData(null);
  }, [document.id, versions]);
  useEffect(() => {
    if (!base) return;
    let live = true;
    setLoading(true);
    setError("");
    setData(null);
    api(
      `document/${encodeURIComponent(document.id)}/compare?base=${encodeURIComponent(base)}&page=${page}`,
    )
      .then((result) => {
        if (live) setData(result);
      })
      .catch((reason) => {
        if (live) setError(reason.message);
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [document.id, base, page]);
  if (!candidates.length)
    return (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description="目前只有一个版本，上传新版或修正登记信息后可在这里比较"
      />
    );
  const selected = candidates.find((version) => version.id === base);
  return (
    <section className="version-comparison">
      <div className="comparison-toolbar">
        <label>选择基准版本</label>
        <Select
          aria-label="对比基准版本"
          value={base || undefined}
          onChange={(value) => {
            setBase(value);
            setPage(1);
          }}
          options={candidates.map((version) => ({
            value: version.id,
            label: `${version.version} · ${date(version.created_at)} · ${version.id.slice(-6)}`,
          }))}
        />
      </div>
      <p className="small-note">
        基准：{selected?.version} → 当前查看：{document.version}
        。只比较已保存片段及登记信息，未保存的PDF内容不参与比较。
      </p>
      {error && <Alert type="error" title={error} />}
      {loading && (
        <div className="comparison-loading">
          <Spin />
          <span>正在比较已保存的内容…</span>
        </div>
      )}
      {data && (
        <>
          <div className="comparison-summary">
            {[
              ["added", "新增"],
              ["removed", "删除"],
              ["changed", "正文变化"],
              ["availability_changed", "检索状态变化"],
              ["unchanged", "未变化"],
            ].map(([key, label]) => (
              <span key={key}>
                {label}
                <b>{data.summary[key]}</b>
              </span>
            ))}
          </div>
          {!!data.metadata_changes.length && (
            <div className="metadata-differences">
              <h4>登记信息差异</h4>
              <div className="difference-column-labels">
                <span>字段</span>
                <span>基准版本</span>
                <span>当前查看版本</span>
              </div>
              {data.metadata_changes.filter((change) => change.field !== "domain" || !data.metadata_changes.some((c) => c.field === "domains")).map((item) => (
                <div key={item.field}>
                  <strong>{fieldNames[item.field] || item.field}</strong>
                  <span className="before-value">
                    {displayValue(item.field, item.before, domains)}
                  </span>
                  <span className="after-value">
                    {displayValue(item.field, item.after, domains)}
                  </span>
                </div>
              ))}
            </div>
          )}
          {!data.total && (
            <p className="comparison-no-change">
              已保存片段的正文和检索暂停状态没有变化。
            </p>
          )}
          {data.rows.map((row, index) => (
            <article className="comparison-row" key={`${page}-${index}`}>
              <h4>{kinds[row.kind]}</h4>
              <div className="comparison-texts">
                <div className="before-text">
                  <span>基准版本</span>
                  {row.before ? (
                    <>
                      <strong>{row.before.location}</strong>
                      <Tag color={row.before.withheld ? "orange" : undefined}>
                        {row.before.withheld ? "已暂停" : "未暂停"}
                      </Tag>
                      <pre>{row.before.content}</pre>
                    </>
                  ) : (
                    <p>此处无对应片段</p>
                  )}
                </div>
                <div className="after-text">
                  <span>当前查看版本</span>
                  {row.after ? (
                    <>
                      <strong>{row.after.location}</strong>
                      <Tag color={row.after.withheld ? "orange" : undefined}>
                        {row.after.withheld ? "已暂停" : "未暂停"}
                      </Tag>
                      <pre>{row.after.content}</pre>
                    </>
                  ) : (
                    <p>此处无对应片段</p>
                  )}
                </div>
              </div>
            </article>
          ))}
          {data.total > data.page_size && (
            <Pagination
              size="small"
              current={page}
              total={data.total}
              pageSize={data.page_size}
              showSizeChanger={false}
              onChange={setPage}
            />
          )}
        </>
      )}
    </section>
  );
}
