import React from "react";

export default function SourcePageLinks({ evidence }) {
  const references = evidence.unit_metadata?.source_attachments || [];
  const pages = references.flatMap((ref) =>
    (ref.locations || [])
      .filter((loc) => loc.original_sha256 === evidence.sha256 && Number.isInteger(loc.pdf_page) && loc.pdf_page > 0)
      .map((loc) => ({ label: ref.label, page: loc.pdf_page })),
  );
  const unique = [...new Map(pages.map((item) => [`${item.label}:${item.page}`, item])).values()];
  const unavailable = references.some((ref) => ref.status === "unresolved" || ref.locations?.some((loc) => loc.payload_present === false));
  if (!unique.length && !unavailable) return null;
  return (
    <details className="source-related-pages">
      <summary>关联图表与公式原页</summary>
      <div className="source-actions">
        {unique.map((item) => (
          <a key={`${item.label}:${item.page}`} href={`/api/original/${encodeURIComponent(evidence.doc_id)}#page=${item.page}`} target="_blank" rel="noreferrer">
            {item.label} · 第{item.page}页
          </a>
        ))}
      </div>
      {unavailable && <small>部分图表尚未取得图片或精确定位，请回原件核对。</small>}
    </details>
  );
}
