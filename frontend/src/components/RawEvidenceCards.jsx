import React from "react";
import AnswerMarkdown from "./AnswerMarkdown";
import SourcePageLinks from "./SourcePageLinks";

export default function RawEvidenceCards({ evidence, openDetail, inspect }) {
  return (
    <div className="raw-evidence-list">
      <p className="raw-evidence-intro">以下为取回的原文，未调用回答模型。</p>
      {evidence.map((item) => (
        <article className="raw-evidence-card" key={item.citation}>
          <div className="raw-evidence-heading">
            <button
              className="inline-citation"
              onClick={() => inspect(item.citation)}
            >
              {item.citation}
            </button>
            <button onClick={() => openDetail(item.doc_id)}>
              {item.title}
            </button>
          </div>
          <div className="raw-evidence-location">{item.location}</div>
          <AnswerMarkdown text={item.content} />
          {item.unit_metadata?.context_included && (
            <p className="raw-evidence-context">
              已包含关联原文上下文，出处分别保留。
            </p>
          )}
          <SourcePageLinks evidence={item} />
          <div className="source-actions">
            <button onClick={() => openDetail(item.doc_id)}>
              查看资料与版本
            </button>
            <a
              href={`/api/original/${encodeURIComponent(item.doc_id)}`}
              target="_blank"
              rel="noreferrer"
            >
              打开原件
            </a>
          </div>
        </article>
      ))}
    </div>
  );
}
