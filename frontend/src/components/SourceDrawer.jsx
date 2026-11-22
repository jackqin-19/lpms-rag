import React, { useEffect, useState } from "react";
import {
  Button,
  Tag,
  Drawer,
  Spin,
  Alert,
  Collapse,
  Tooltip,
} from "antd";
import { categoryLabel, langNames, date } from "../lib/catalog";
import Icon from "./Icon";
import { StatusTag, FileMark } from "./common";
import DocumentReader, { pauseReason } from "./DocumentReader";
import RetrievalReadiness from "./RetrievalReadiness";
import VersionComparison from "./VersionComparison";
import DocumentTabs from "./DocumentTabs";

export default function SourceDrawer({
  domains, onCategories, detail,
  setDetail,
  loadingDetail,
  detailUnits,
  history,
  openDetail,
  withdraw,
  reviewForm,
  setReviewOpen,
  detailSequence,
  onUploadVersion,
  onPrepareRetrieval,
  onEditMetadata,
  onQuestionDocument,
}) {
  const [activeTab, setActiveTab] = useState("body");
  const [compare, setCompare] = useState(false);
  useEffect(() => {
    setActiveTab("body");
    setCompare(false);
  }, [detail?.id]);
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
      width={compare ? 1180 : 920}
      title="查看资料与启用检索"
      footer={
        detail?.status && (
          <div className="drawer-footer">
            <span>
              <StatusTag status={detail.status} />
              <small className="source-footer-note">
                {detail.retrieval_readiness?.keyword_ready
                  ? "当前版本已参与文字检索"
                  : detail.published
                    ? "已启用，但没有可检索片段"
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
                {categoryLabel(detail.metadata, domains)}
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
              <Button type="link" onClick={() => onCategories({ document: detail })}>修改分类</Button>
              <Button type="link" onClick={() => onUploadVersion(detail)}>
                上传新版
              </Button>
              <Tooltip
                title={
                  history?.versions?.[0]?.id !== detail.id
                    ? "请先在历史版本中打开最新处理版本，再修改登记信息"
                    : "无需重新上传原件，保存为待检查版本"
                }
              >
                <Button
                  type="link"
                  disabled={history?.versions?.[0]?.id !== detail.id}
                  onClick={() => onEditMetadata(detail)}
                >
                  修改登记信息
                </Button>
              </Tooltip>
              <Tooltip
                title={
                  detail.retrieval_readiness?.keyword_ready
                    ? "新建对话，仅检索当前这个版本"
                    : "当前版本启用且有可检索片段后可试问"
                }
              >
                <Button
                  type="link"
                  disabled={!detail.retrieval_readiness?.keyword_ready}
                  onClick={() => onQuestionDocument(detail)}
                >
                  在本文献中提问
                </Button>
              </Tooltip>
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
            <div className="document-facts">
              <div className={"coverage-fact " + detail.coverage?.mode}>
                <span>处理范围</span>
                <strong>{detail.coverage?.label || "处理范围未记录"}</strong>
                <p>{detail.coverage?.limits}</p>
                {detail.coverage?.pdf_pages_total != null && (
                  <small>
                    原PDF {detail.coverage.pdf_pages_total} 页
                    {Array.isArray(detail.coverage.empty_pdf_pages) &&
                      ` · 无提取文字 ${detail.coverage.empty_pdf_pages.length} 页`}
                  </small>
                )}
                {detail.coverage?.mode === "selected" && (
                  <small>
                    {detail.coverage?.pdf_pages_total == null ? "原件总页数未记录；" : ""}
                    全文覆盖率未确认，不能从片段数推算。
                  </small>
                )}
              </div>
              <div className="retrieval-fact">
                <span>检索准备情况</span>
                <RetrievalReadiness value={detail.retrieval_readiness} />
                <p>
                  已保存 {detail.chunks} 段 · 暂停 {detail.withheld_chunks || 0}{" "}
                  段
                </p>
                {detail.retrieval_readiness?.keyword_ready &&
                  ["failed", "pending"].includes(
                    detail.retrieval_readiness.state,
                  ) && (
                    <Button
                      size="small"
                      onClick={() => onPrepareRetrieval(detail.id)}
                    >
                      重新准备此版本检索
                    </Button>
                  )}
                {detail.retrieval_readiness?.state === "failed" && (
                  <p className="task-error">
                    {detail.retrieval_readiness.task_error ||
                      "准备任务失败，请查看处理任务"}
                  </p>
                )}
              </div>
            </div>
            <Collapse
              ghost
              size="small"
              items={[
                {
                  key: "scope",
                  label: "收录内容、适用范围与限制",
                  children: (
                    <div className="scope-box">
                      <strong>资料适用范围</strong>
                      <p>
                        {detail.metadata.scope || "尚未登记，请对照原件核对。"}
                      </p>
                      <small>
                        设备：
                        {detail.equipment === "*"
                          ? "未知"
                          : detail.equipment}{" "}
                        <b>·</b> 工况：
                        {detail.condition === "*" ? "未知" : detail.condition}
                      </small>
                    </div>
                  ),
                },
              ]}
            />
            <DocumentTabs
              activeKey={activeTab}
              onChange={setActiveTab}
              items={[
                {
                  key: "body",
                  label: "已保存正文",
                  children: (
                    <>
                      <div className="tab-explainer">
                        <strong>
                          {detail.coverage?.mode === "selected"
                            ? "这里是选入的原文，不是全文"
                            : "这里检查程序读取到的文字"}
                        </strong>
                        <p>
                          {detail.coverage?.mode === "selected"
                            ? "当前正文由预先选取的原文片段组成，未纳入的内容不会被检索。可按已记录页码查看，并对照原件确认上下文。"
                            : "可搜索文字、选择已记录页码，并对照原件检查缺行、乱码、数字和公式。空白提取页也会保留提示；有文字不代表图表已完整解析。"}
                        </p>
                      </div>
                      {!!detail.warnings?.length && (
                        <Collapse
                          ghost
                          size="small"
                          items={[
                            {
                              key: "warnings",
                              label: `解析提示（${detail.warnings.length}）· 检查时请展开`,
                              children: (
                                <div className="source-warnings">
                                  {detail.warnings.map((w, i) => (
                                    <Alert key={i} title={w} type="warning" />
                                  ))}
                                </div>
                              ),
                            },
                          ]}
                        />
                      )}
                      <DocumentReader
                        document={detail}
                        blocks={detail.reading_blocks || []}
                        compare={compare}
                        setCompare={setCompare}
                      />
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
                      <DocumentReader
                        document={detail}
                        units
                        compare={compare}
                        setCompare={setCompare}
                        blocks={detailUnits.map((unit) => ({
                          label: unit.location,
                          text: unit.content,
                          pdf_pages:
                            unit.metadata?.pdf_pages ||
                            (unit.metadata?.pdf_page
                              ? [unit.metadata.pdf_page]
                              : []),
                          withheld:
                            unit.metadata?.retrieval_status === "withheld",
                          withheld_reasons: [
                            pauseReason(
                              unit.metadata?.resource_review?.withheld_reasons,
                            ),
                          ],
                        }))}
                      />
                      {!detailUnits.length && (
                        <p className="small-note">
                          当前版本没有可展示的片段，请先检查已保存正文。
                        </p>
                      )}
                    </>
                  ),
                },
                {
                  key: "compare",
                  label: "版本对比",
                  children: (
                    <VersionComparison domains={domains}
                      document={detail}
                      versions={history?.versions || []}
                    />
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
                          更新资料请点“上传新版”，系统会绑定到这份资料。新文件可以改名，历史原件和版本分别保留；导入面板也可选择“更新已有资料”。
                        </p>
                      </div>
                      <Button onClick={() => onUploadVersion(detail)}>
                        给这份资料上传新版
                      </Button>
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
                              {date(v.created_at)} · {v.chunks} 个片段 ·{" "}
                              {v.filename}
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
                                categories_changed: "调整文献分类",
                                metadata_edited:
                                  "登记信息已修正，生成待检查版本",
                              }[e.action] || e.action}
                            </strong>
                            <small>{date(e.created_at)}</small>
                            {e.detail.review_note && (
                              <p>{e.detail.review_note}</p>
                            )}
                            {e.detail.reason && <p>{e.detail.reason}</p>}
                            {e.detail.note && <p>{e.detail.note}</p>}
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
