import React from "react";
import { Button, Input, Tag, Drawer, Tabs, Spin, Alert } from "antd";
import { domains, langNames, date } from "../lib/catalog";
import Icon from "./Icon";
import { StatusTag, FileMark } from "./common";
const { TextArea } = Input;

export default function SourceDrawer({
  detail,
  setDetail,
  loadingDetail,
  detailUnits,
  history,
  openDetail,
  withdraw,
  reviewForm,
  setReviewOpen,
  detailSequence,
}) {
  return (
    <Drawer
      open={!!detail}
      onClose={() => {
        detailSequence.current++;
        setDetail(null);
      }}
      width={850}
      title="资料原文与版本"
      footer={
        detail?.status && (
          <div className="drawer-footer">
            <span>
              <StatusTag status={detail.status} />
            </span>
            <div className="button-row">
              {detail.published && (
                <Button danger onClick={withdraw}>
                  撤回版本
                </Button>
              )}
              <Button
                type="primary"
                onClick={() => {
                  reviewForm.resetFields();
                  setReviewOpen(true);
                }}
              >
                {detail.published ? "补充核对记录" : "核对并发布"}
              </Button>
            </div>
          </div>
        )
      }
    >
      {loadingDetail ? (
        <Spin />
      ) : (
        detail?.metadata && (
          <>
            <div className="source-detail-head">
              <FileMark type={detail.metadata.material_type} />
              <div>
                <span className="eyebrow">SOURCE DOCUMENT</span>
                <h2>{detail.title}</h2>
              </div>
            </div>
            <div className="source-chips">
              <Tag>{detail.version}</Tag>
              <Tag>
                {domains.find((d) => d.key === detail.metadata.domain)?.label ||
                  "待归类"}
              </Tag>
              <Tag>{langNames[detail.metadata.language] || "待登记"}</Tag>
            </div>
            <div className="source-links">
              <a
                href={"/api/original/" + detail.id}
                target="_blank"
                rel="noreferrer"
              >
                <Icon name="file" size={15} />
                打开原件
              </a>
              <a href={"/api/document/" + detail.id + "/export"}>
                <Icon name="upload" size={15} />
                导出知识条目
              </a>
              {/^https?:\/\//i.test(
                detail.metadata.source_url ||
                  detail.metadata.notice_url ||
                  detail.metadata.download_url ||
                  "",
              ) && (
                <a
                  href={
                    detail.metadata.source_url ||
                    detail.metadata.notice_url ||
                    detail.metadata.download_url
                  }
                  target="_blank"
                  rel="noreferrer"
                >
                  <Icon name="link" size={15} />
                  原始发布页面
                </a>
              )}
            </div>
            <div className="scope-box">
              <strong>资料适用范围</strong>
              <p>{detail.metadata.scope || "尚未登记，请对照原件核对。"}</p>
              <small>
                设备：{detail.equipment === "*" ? "未知" : detail.equipment}{" "}
                <b>·</b> 工况：
                {detail.condition === "*" ? "未知" : detail.condition}
              </small>
            </div>
            <Tabs
              items={[
                {
                  key: "body",
                  label: "提取正文",
                  children: (
                    <>
                      <div className="source-warnings">
                        {detail.warnings?.map((w, i) => (
                          <Alert key={i} title={w} type="warning" />
                        ))}
                      </div>
                      <pre className="source-body">{detail.body}</pre>
                    </>
                  ),
                },
                {
                  key: "units",
                  label: `知识条目 (${detailUnits.length})`,
                  children: detailUnits.map((u, i) => (
                    <article className="unit-row" key={u.id}>
                      <div>
                        <span className="unit-index">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        <strong>{u.location}</strong>
                        {u.metadata?.retrieval_status === "withheld" && <Tag color="orange">暂不参与检索</Tag>}
                      </div>
                      <p>{u.content}</p>
                    </article>
                  )),
                },
                {
                  key: "history",
                  label: "版本与核对记录",
                  children: (
                    <>
                      <h3>资料版本</h3>
                      {history?.versions?.map((v) => (
                        <button
                          className="version-row"
                          key={v.id}
                          onClick={() => openDetail(v.id)}
                        >
                          <span>
                            {v.version}
                            <small>{date(v.created_at)}</small>
                          </span>
                          <StatusTag status={v.status} />
                        </button>
                      ))}
                      <h3 className="audit-title">操作记录</h3>
                      {history?.events?.map((e) => (
                        <div className="audit-row" key={e.id}>
                          <i />
                          <div>
                            <strong>
                              {{
                                ingested: "原文已整理",
                                published: "核对并发布",
                                withdrawn: "版本已撤回",
                                legacy_migrated: "历史数据迁入",
                                postgresql_migrated: "迁入PostgreSQL",
                                resource_review_synced: "资源核对结果已同步",
                              }[e.action] || e.action}
                            </strong>
                            <small>{date(e.created_at)}</small>
                            {e.detail.review_note && (
                              <p>{e.detail.review_note}</p>
                            )}
                            {e.detail.reason && <p>{e.detail.reason}</p>}
                          </div>
                        </div>
                      ))}
                    </>
                  ),
                },
              ]}
            />
            <div className="fingerprint">
              原件 SHA-256 <code>{detail.sha256}</code>
            </div>
          </>
        )
      )}
    </Drawer>
  );
}
