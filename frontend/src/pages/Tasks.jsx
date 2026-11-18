import React from "react";
import { Button, Input, Table } from "antd";
import { date } from "../lib/catalog";
import Icon from "../components/Icon";
import { StatusTag, InfoEmpty } from "../components/common";
const { TextArea } = Input;
export default function Tasks({
  status,
  jobs,
  load,
  openDetail,
  setUploadOpen,
}) {
  return (
    <>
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
                          ? "资料解析与知识单元整理"
                          : "已发布资料语义编码"}
                      </small>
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
                    <span className="task-error">{j.error}</span>
                  ) : j.status === "completed" ? (
                    j.kind === "ingest" ? (
                      <button
                        className="text-link"
                        onClick={() => openDetail(j.result.id)}
                      >
                        {j.result.chunks} 个知识单元 · 查看资料版本{" "}
                        <Icon name="arrow" size={14} />
                      </button>
                    ) : (
                      <span className="success-text">
                        新增编码 {j.result.indexed} 个单元
                      </span>
                    )
                  ) : (
                    <span className="muted">
                      {j.status === "running"
                        ? "正在处理原件，请稍候"
                        : "原件已留存，等待开始"}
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
        新资料处理完成后先进入待核对状态。只有核对并发布的版本参与检索；处理失败不会替换现有发布版本。
      </p>
    </>
  );
}
