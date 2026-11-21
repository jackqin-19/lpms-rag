import React, { useEffect, useMemo, useState } from "react";
import { Button, Input, Select, Tag, Pagination, Empty } from "antd";

export const pauseReason = (reasons = []) =>
  reasons
    .map(
      (reason) =>
        ({
          source_internal_difference_pending_review:
            "原文条款的状态编码存在差异，尚未确认解释，未擅自决定哪条正确",
          source_content_issue_pending_review:
            "原文内容存在待核对问题，请查看原页",
          incomplete_source_fragment: "原文片段不完整",
          original_text_check_pending: "原文对照尚未完成",
          legal_or_generic_software_boilerplate:
            "通用法律或软件套话，暂不作为专业检索依据",
        })[reason] || reason,
    )
    .join("；") || "暂停原因未登记，请查看处理记录";

function Highlight({ text = "", query }) {
  const term = query.trim();
  if (!term) return text;
  const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return text
    .split(new RegExp(`(${escaped})`, "gi"))
    .map((part, i) =>
      part.toLowerCase() === term.toLowerCase() ? (
        <mark key={i}>{part}</mark>
      ) : (
        part
      ),
    );
}

export default function DocumentReader({
  document,
  blocks = [],
  compare,
  setCompare,
  units = false,
}) {
  const [query, setQuery] = useState("");
  const [page, setPage] = useState("");
  const [status, setStatus] = useState("");
  const [batch, setBatch] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [previewError, setPreviewError] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(true);
  useEffect(() => {
    setQuery("");
    setPage("");
    setStatus("");
    setBatch(1);
  }, [document.id]);
  const pages = useMemo(
    () =>
      [...new Set(blocks.flatMap((block) => block.pdf_pages || []))]
        .filter((value) => Number.isInteger(value) && value > 0)
        .sort((a, b) => a - b),
    [blocks],
  );
  const filtered = blocks.filter(
    (block) =>
      (!page || block.pdf_pages?.includes(Number(page))) &&
      (!status || (status === "paused" ? block.withheld : !block.withheld)) &&
      (!query.trim() ||
        `${block.label}\n${block.text}`
          .toLowerCase()
          .includes(query.trim().toLowerCase())),
  );
  const visible = filtered.slice((batch - 1) * 10, batch * 10);
  const pdf = document.original_suffix === ".pdf";
  const originalPage = Number(page) || visible[0]?.pdf_pages?.[0] || 1;
  const originalUrl = `/api/original/${encodeURIComponent(document.id)}#page=${originalPage}`;
  const previewUrl = `/api/document/${encodeURIComponent(document.id)}/page/${originalPage}`;
  useEffect(() => {
    setZoom(1);
    setPreviewError(false);
    setPreviewLoading(true);
  }, [previewUrl]);
  const resetBatch = (set) => (value) => {
    set(value);
    setBatch(1);
  };
  return (
    <div className="document-reader">
      <div className="reader-toolbar">
        <Input
          aria-label={units ? "搜索检索片段" : "搜索已保存正文"}
          placeholder="搜索文字、页码或段号"
          value={query}
          onChange={(event) => resetBatch(setQuery)(event.target.value)}
          allowClear
        />
        {pages.length > 0 && (
          <Select
            aria-label={units ? "片段页码" : "正文页码"}
            value={page}
            onChange={resetBatch(setPage)}
            options={[
              { value: "", label: "全部已记录页" },
              ...pages.map((value) => ({
                value: String(value),
                label: `PDF第${value}页`,
              })),
            ]}
            showSearch
            optionFilterProp="label"
          />
        )}
        {units && (
          <Select
            aria-label="片段检索状态"
            value={status}
            onChange={resetBatch(setStatus)}
            options={[
              { value: "", label: "全部片段" },
              { value: "active", label: "未暂停" },
              { value: "paused", label: "已暂停" },
            ]}
          />
        )}
        {pdf && (
          <Button onClick={() => setCompare(!compare)}>
            {compare ? "收起原件对照" : "对照原件"}
          </Button>
        )}
      </div>
      <p className="reader-count">
        当前找到 {filtered.length} {units ? "个片段" : "个正文块"}
        {pages.length
          ? ` · 可按${pages.length}个已记录页定位`
          : " · 当前未记录PDF页码"}
        。数量不代表原件全文覆盖率。
      </p>
      <div
        className={"reader-columns" + (compare && pdf ? " with-original" : "")}
      >
        <div className="reader-text-pane">
          {!filtered.length && (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description="当前条件下没有内容，可清除搜索或更换页码"
            />
          )}
          {visible.map((block, index) => (
            <article
              className={"reading-block" + (block.withheld ? " is-paused" : "")}
              key={`${(batch - 1) * 10 + index}-${block.label}`}
            >
              <div className="reading-block-head">
                <strong>
                  <Highlight text={block.label} query={query} />
                </strong>
                {block.withheld && <Tag color="orange">已暂停检索</Tag>}
              </div>
              {block.withheld && (
                <p className="pause-reason">
                  <b>暂停原因：</b>
                  {(block.withheld_reasons || []).join("；") ||
                    "未登记，请对照原件"}
                </p>
              )}
              {block.text.trim() ? (
                <pre>
                  <Highlight text={block.text} query={query} />
                </pre>
              ) : (
                <p className="empty-page-note">
                  此页未提取到文字；请查看原件，可能是图片页或扫描页。
                </p>
              )}
              {pdf && (
                <div className="reading-block-actions">
                  {(block.pdf_pages || []).map((value) => (
                    <Button
                      size="small"
                      type="link"
                      key={value}
                      onClick={() => {
                        setPage(String(value));
                        setBatch(1);
                        setCompare(true);
                      }}
                    >
                      对照PDF第{value}页
                    </Button>
                  ))}
                  <a href={`/api/original/${encodeURIComponent(document.id)}#page=${block.pdf_pages?.[0] || originalPage}`} target="_blank" rel="noreferrer">
                    新窗口打开原件
                  </a>
                </div>
              )}
            </article>
          ))}
        </div>
        {compare && pdf && (
          <aside className="reader-original-pane">
            <div>
              <strong>原件 · PDF第{originalPage}页</strong>
              <a href={originalUrl} target="_blank" rel="noreferrer">
                新窗口打开
              </a>
            </div>
            <div className="preview-zoom-controls">
              <Button
                size="small"
                onClick={() => setZoom((value) => Math.max(1, value - 0.5))}
                disabled={zoom <= 1}
              >
                缩小
              </Button>
              <span>{Math.round(zoom * 100)}%</span>
              <Button
                size="small"
                onClick={() => setZoom((value) => Math.min(2.5, value + 0.5))}
                disabled={zoom >= 2.5}
              >
                放大
              </Button>
            </div>
            {previewLoading && !previewError && (
              <p className="preview-message">正在加载原页…</p>
            )}
            {previewError ? (
              <p className="preview-message">
                原页预览未能加载。可在新窗口打开留存PDF查看。
              </p>
            ) : (
              <div className="reader-original-image">
                <img
                  key={previewUrl}
                  src={previewUrl}
                  alt={`留存PDF第${originalPage}页`}
                  style={{ width: `${zoom * 100}%` }}
                  onLoad={() => setPreviewLoading(false)}
                  onError={() => {
                    setPreviewError(true);
                    setPreviewLoading(false);
                  }}
                />
              </div>
            )}
            <small>
              此处直接渲染留存PDF原页，仅供对照；不表示图表、公式内容已解析入库。
            </small>
          </aside>
        )}
      </div>
      {filtered.length > 10 && (
        <Pagination
          size="small"
          current={batch}
          pageSize={10}
          total={filtered.length}
          showSizeChanger={false}
          onChange={setBatch}
        />
      )}
    </div>
  );
}
