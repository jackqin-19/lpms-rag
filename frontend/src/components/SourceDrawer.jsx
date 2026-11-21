import React, { useEffect, useState } from "react";
import { Button, Tag, Drawer, Tabs, Spin, Alert, Collapse } from "antd";
import { domains, langNames, date } from "../lib/catalog";
import Icon from "./Icon";
import { StatusTag, FileMark } from "./common";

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
  const [activeTab, setActiveTab] = useState("body");
  useEffect(() => setActiveTab("body"), [detail?.id]);
  const liveVersion = history?.versions?.find((version) => version.published);
  const startReview = () => {
    reviewForm.resetFields();
    reviewForm.setFieldsValue({ qualified: !!detail.qualified });
    setReviewOpen(true);
  };
  return (
    <Drawer
      open={!!detail}
      onClose={() => {
        detailSequence.current++;
        setDetail(null);
      }}
      width={850}
      title="查看资料与启用检索"
      footer={
        detail?.status && (
          <div className="drawer-footer">
            <span>
              <StatusTag status={detail.status} />
              <small className="source-footer-note">
                {detail.published
                  ? "当前版本已参与文字检索"
                  : "当前版本未参与问答检索"}
              </small>
            </span>
            <div className="button-row">
              {detail.published && (
                <Button danger onClick={withdraw}>
                  停用此版本
                </Button>
              )}
              <Button type="primary" onClick={startReview}>
                {detail.published ? "补充检查记录" : "检查完成，启用检索"}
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
                导出检索片段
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
            <div className="source-reading-guide">
              <strong>
                {detail.published
                  ? "这份资料已经可以用于问答"
                  : "先检查内容，再让问答使用这份资料"}
              </strong>
              <p>① 打开原件对照文字　② 检查问答片段和出处　③ 确认后启用检索</p>
              <small>
                系统只读取和分段，不会自动确认工程结论，也不会把模型解释当作原文。
              </small>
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
              activeKey={activeTab}
              onChange={setActiveTab}
              items={[
                {
                  key: "body",
                  label: "文件读取结果",
                  children: (
                    <>
                      <div className="tab-explainer">
                        <strong>这里看文件有没有被正确读出来</strong>
                        <p>
                          这是程序从文件中读出的文字。对照“打开原件”，检查是否缺行、乱码，尤其留意数字、表格和公式。它不是模型总结，也不一定包含原件的全部图文。
                        </p>
                        <Button
                          size="small"
                          onClick={() => setActiveTab("units")}
                        >
                          接着看问答会用哪些片段 <Icon name="arrow" size={13} />
                        </Button>
                      </div>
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
                  label: `问答检索片段 (${detailUnits.length})`,
                  children: (
                    <>
                      <div className="tab-explainer">
                        <strong>提问时，系统从这些原文片段中寻找依据</strong>
                        <p>
                          原来的“知识条目”就是带出处的检索片段。核对片段是否完整、出处是否正确；标为暂停的片段不会参与检索。你不需要自己逐段录入。
                        </p>
                      </div>
                      {detailUnits.map((u, i) => (
                        <article className="unit-row" key={u.id}>
                          <div>
                            <span className="unit-index">
                              {String(i + 1).padStart(2, "0")}
                            </span>
                            <strong>{u.location}</strong>
                            {u.metadata?.retrieval_status === "withheld" && (
                              <Tag color="orange">暂不参与检索</Tag>
                            )}
                          </div>
                          <p>{u.content}</p>
                        </article>
                      ))}
                      {!detailUnits.length && (
                        <p className="small-note">
                          当前版本没有可展示的片段，请先检查文件读取结果。
                        </p>
                      )}
                    </>
                  ),
                },
                {
                  key: "history",
                  label: "历史版本与操作",
                  children: (
                    <>
                      <div className="tab-explainer">
                        <strong>同一份资料，每次处理结果分别保存</strong>
                        <p>
                          {liveVersion
                            ? `当前用于问答的版本：${liveVersion.version}。`
                            : "这份资料目前没有启用的版本。"}{" "}
                          新草稿不会影响现有问答；启用另一个版本后，旧版本停止检索，但原件和记录保留。
                        </p>
                        <p>
                          更新资料：在“导入资料”上传同名文件，并填写新的版本标识。当前按文件名归组，文件名不同会成为另一份资料；请勿用同名文件导入两份无关资料。
                        </p>
                      </div>
                      <h3>点击某一版本，查看当时的内容</h3>
                      {history?.versions?.map((v) => (
                        <button
                          className="version-row"
                          key={v.id}
                          onClick={() => openDetail(v.id)}
                        >
                          <span>
                            {v.version}
                            {v.id === detail.id && (
                              <em className="version-current">正在查看</em>
                            )}
                            <small>
                              {date(v.created_at)} · {v.chunks} 个片段
                            </small>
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
                                published: "检查记录已保存 / 已启用检索",
                                withdrawn: "已停用检索",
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
            <Collapse
              ghost
              size="small"
              items={[
                {
                  key: "fingerprint",
                  label: "查看文件校验信息",
                  children: (
                    <div className="fingerprint">
                      原件 SHA-256 <code>{detail.sha256}</code>
                    </div>
                  ),
                },
              ]}
            />
          </>
        )
      )}
    </Drawer>
  );
}
