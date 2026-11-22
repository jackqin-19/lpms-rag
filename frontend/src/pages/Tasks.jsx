import React, { useEffect, useState } from "react";
import { Button, Input, Table } from "antd";
import { date } from "../lib/catalog";
import Icon from "../components/Icon";
import { api } from "../lib/api";
import { StatusTag, InfoEmpty } from "../components/common";
const { TextArea } = Input;
function TrackedImport({ id, jobs, openDetail, retry, retrying }) {
  const listed = jobs.find((job) => job.id === id);
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (listed) return;
    let active = true;
    api("task/" + encodeURIComponent(id)).then((job) => {
      if (active) { setSaved(job); setError(""); }
    }).catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [id, jobs, listed]);
  const job = listed || saved;
  const revision = job?.latest_retry?.document_id || job?.result?.id;
  return (
    <section className="task-next-step tracked-import" aria-label="本次导入">
      <div>
        <small>本次导入</small>
        <strong>{job?.label || "正在读取任务"}</strong>
        <div role="status">
          {job && <StatusTag status={job.status} />}
          {job?.status === "completed" && "整理结果已就绪，请对照原件检查。"}
          {job?.status === "queued" && "文件已接收，正在等待整理。"}
          {job?.status === "running" && "正在读取原件并整理检索片段。"}
          {job?.status === "failed" && job.error}
          {!listed && error && ("获取任务状态失败 · " + error)}
        </div>
      </div>
      {revision ? (
        <Button type="primary" onClick={() => openDetail(revision)}>检查这份资料</Button>
      ) : job?.status === "failed" && (
        <Button loading={retrying === job.id} onClick={() => retry(job)}>跟踪重试任务</Button>
      )}
    </section>
  );
}
export default function Tasks({
  status,
  jobs,
  trackedId,
  load,
  openDetail,
  setUploadOpen,
  retryIngest,
}) {
  const [retrying, setRetrying] = useState("");
  const retry = async (job) => {
    setRetrying(job.id);
    try {
      await retryIngest(job);
    } finally {
      setRetrying("");
    }
  };
  return (
    <>
      {trackedId ? (
        <TrackedImport key={trackedId} id={trackedId} jobs={jobs} openDetail={openDetail} retry={retry} retrying={retrying} />
      ) : <div className="task-next-step">
        <strong>整理完成后，下一步做什么？</strong>
        <p>
          文件整理任务完成后，点击右侧“查看整理结果”，对照原件检查文字和片段。语义检索准备任务会在启用后自动排队。
        </p>
      </div>}
      <div className="task-summary">
        {[
          ["queued", "等待处理"],
          ["running", "正在处理"],
          ["completed", "已经完成"],
          ["failed", "需要检查"],
        ].map(([s, label]) => (
          <div key={s}>
            <span className={"task-dot " + s} />
            <span>{label}</span>
            <b>{status?.tasks?.[s] || 0}</b>
          </div>
        ))}
        <span className="worker-indicator">
          <i className={status?.worker.online ? "online-dot" : "offline-dot"} />
          {status?.worker.online ? "后台处理服务在线" : "后台处理服务未连接"}
        </span>
      </div>
      <section className="panel tasks-panel">
        <div className="section-title">
          <h2>处理记录</h2>
          <Button
            size="small"
            type="text"
            icon={<Icon name="refresh" size={15} />}
            onClick={() => load()}
          >
            刷新
          </Button>
        </div>
        {jobs.length ? (
          <Table
            rowKey="id"
            dataSource={jobs}
            pagination={jobs.length > 10 ? { pageSize: 10 } : false}
            columns={[
              {
                title: "任务",
                render: (_, j) => (
                  <div className="task-name">
                    <span className="task-icon">
                      <Icon name={j.kind === "ingest" ? "file" : "refresh"} />
                    </span>
                    <span>
                      <strong>{j.label}</strong>
                      <small>
                        {j.kind === "ingest"
                          ? "读取文件文字，拆成带出处的问答片段"
                          : "准备语义检索，让系统能按含义找资料"}
                      </small>
                      {j.retry_of && (
                        <small>从失败任务重新整理 · 原件与登记信息沿用</small>
                      )}
                    </span>
                  </div>
                ),
              },
              {
                title: "状态",
                width: 120,
                render: (_, j) => <StatusTag status={j.status} />,
              },
              {
                title: "提交时间",
                width: 135,
                dataIndex: "created_at",
                render: date,
              },
              {
                title: "处理结果",
                width: 260,
                render: (_, j) =>
                  j.error ? (
                    <div className="task-failure">
                      <span className="task-error">{j.error}</span>
                      {j.kind === "ingest" &&
                        (j.latest_retry?.status === "completed" &&
                        j.latest_retry.document_id ? (
                          <Button
                            size="small"
                            type="link"
                            onClick={() =>
                              openDetail(j.latest_retry.document_id)
                            }
                          >
                            查看重试结果
                          </Button>
                        ) : ["queued", "running"].includes(
                            j.latest_retry?.status,
                          ) ? (
                          <small>已提交重试，正在处理</small>
                        ) : (
                          <Button
                            size="small"
                            loading={retrying === j.id}
                            onClick={() => retry(j)}
                          >
                            重试整理
                          </Button>
                        ))}
                    </div>
                  ) : j.status === "completed" ? (
                    j.kind === "ingest" ? (
                      <button
                        className="text-link"
                        onClick={() => openDetail(j.result.id)}
                      >
                        查看整理结果 · {j.result.chunks} 个片段{" "}
                        <Icon name="arrow" size={14} />
                      </button>
                    ) : (
                      <span className="success-text">
                        语义检索准备完成 · 新处理 {j.result.indexed} 个片段
                        {j.revision_id && (
                          <button
                            className="text-link"
                            onClick={() => openDetail(j.revision_id)}
                          >
                            查看该版本
                          </button>
                        )}
                      </span>
                    )
                  ) : (
                    <span className="muted">
                      {j.status === "running"
                        ? j.kind === "ingest"
                          ? "正在读取和分段，请稍候"
                          : "正在准备语义检索，请稍候"
                        : "等待后台处理"}
                    </span>
                  ),
              },
            ]}
            scroll={{ x: 780 }}
          />
        ) : (
          <InfoEmpty
            title="还没有处理任务"
            description="导入资料或更新索引后，在这里查看真实的处理状态和结果。"
            action={
              <Button type="primary" onClick={() => setUploadOpen(true)}>
                导入专业资料
              </Button>
            }
          />
        )}
      </section>
      <p className="footnote">
        显示最近100条处理记录。
        文件整理完成不等于已经用于问答。先检查并启用；处理失败不会替换当前启用的版本。
        重试沿用原件和登记信息；需要更换原文件时请重新上传。
      </p>
    </>
  );
}
