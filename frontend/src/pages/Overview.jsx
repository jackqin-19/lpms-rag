import React from "react";
import { typeNames, langNames } from "../lib/catalog";
import { StatusTag, FileMark } from "../components/common";
import Icon from "../components/Icon";
export default function Overview({
  domains,
  status,
  currentDocs,
  jobs,
  navigate,
  setDomain,
  openDetail,
}) {
  const pending = jobs.filter((j) =>
    ["queued", "running"].includes(j.status),
  ).length;
  return (
    <div className="overview-workbench">
      <div className="stats-grid">
        {[
          [
            "可检索文献",
            status.published,
            "份",
            `${status.pending_review} 个版本待检查`,
            "book",
          ],
          [
            "问答检索片段",
            status.retrievable_chunks ?? status.chunks,
            "个",
            status.withheld_chunks
              ? `另有 ${status.withheld_chunks} 个单元暂不参与检索`
              : `${status.embedded} 个已建立语义索引`,
            "grid",
          ],
          [
            "中文正文",
            status.body_han_chars,
            "字",
            "当前发布正文 · 去重统计",
            "file",
          ],
          [
            "处理任务",
            pending,
            "项",
            `${status.tasks.failed} 项失败记录`,
            "tasks",
          ],
        ].map(([label, value, unit, note, icon]) => (
          <div className="stat-card" key={label}>
            <div className="stat-label">
              {label}
              <Icon name={icon} size={18} />
            </div>
            <div className="stat-value">
              {value?.toLocaleString()}
              <small>{unit}</small>
            </div>
            <p>{note}</p>
          </div>
        ))}
      </div>
      <div className="workbench-grid">
        <section className="panel domain-overview">
          <div className="section-title">
            <h2>专业资料覆盖</h2>
            <span>{domains.length} 个分类</span>
          </div>
          <div className="domain-table-head">
            <span>设备方向</span>
            <span>已发布文献</span>
            <span>知识单元</span>
          </div>
          {domains.map((d) => {
            const actual = status.directions.find((x) => x.key === d.key);
            return (
              <button
                className="domain-table-row"
                key={d.key}
                onClick={() => {
                  setDomain(d.key);
                  navigate("library");
                }}
              >
                <span>
                  <Icon name={d.icon} size={18} />
                  <strong>{d.label}</strong>
                </span>
                <b>{actual?.published || 0}</b>
                <span>
                  {actual?.chunks || 0}
                  <Icon name="chevron" size={13} />
                </span>
              </button>
            );
          })}
        </section>
        <section className="panel quick-actions">
          <div className="section-title">
            <h2>常用操作</h2>
          </div>
          {[
            ["ask", "chat", "基于文献提问", "支持连续追问与引用核对"],
            ["retrieval", "search", "检查原文命中", "直接查看真实检索结果"],
            ["library", "book", "查看知识文献", "按设备方向、语言与状态筛选"],
            ["tasks", "tasks", "查看处理任务", "检查资料解析和索引结果"],
          ].map(([page, icon, title, note]) => (
            <button key={page} onClick={() => navigate(page)}>
              <span className="action-icon">
                <Icon name={icon} size={19} />
              </span>
              <span>
                <strong>{title}</strong>
                <small>{note}</small>
              </span>
              <Icon name="arrow" size={16} />
            </button>
          ))}
        </section>
      </div>
      <section className="panel recent-docs">
        <div className="section-title">
          <h2>近期文献</h2>
          <button className="text-link" onClick={() => navigate("library")}>
            全部文献 <Icon name="arrow" size={14} />
          </button>
        </div>
        {currentDocs.slice(0, 5).map((d) => (
          <button
            className="recent-doc-row"
            key={d.id}
            onClick={() => openDetail(d.id)}
          >
            <FileMark type={d.metadata.material_type} />
            <span>
              <strong>{d.title}</strong>
              <small>
                {d.version} · {typeNames[d.metadata.material_type]} ·{" "}
                {langNames[d.metadata.language]}
              </small>
            </span>
            <span className="doc-unit-count">{d.chunks} 个单元</span>
            <StatusTag status={d.status} />
            <Icon name="chevron" size={14} />
          </button>
        ))}
      </section>
      <div className="workbench-bottom">
        <span>
          <i className={status.worker.online ? "online-dot" : "offline-dot"} />
          后台处理服务{status.worker.online ? "在线" : "未连接"} ·{" "}
          {status.database}
        </span>
        <span>
          验收合格登记 {status.qualified_body_han_chars.toLocaleString()} 字 ·
          与参考库规模分别记录
        </span>
      </div>
    </div>
  );
}
