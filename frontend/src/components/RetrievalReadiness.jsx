import React from "react";

export default function RetrievalReadiness({ value }) {
  if (!value)
    return <span className="readiness-label pending">检索准备情况待读取</span>;
  return (
    <div className="readiness-stack">
      <strong className={`readiness-label ${value.state}`}>
        {value.label}
      </strong>
      {value.keyword_ready && (
        <small>
          文字检索可用 · 语义已就绪 {value.ready_chunks}/{value.total_chunks} 段
        </small>
      )}
      {!value.keyword_ready && <small>当前版本未参与问答检索</small>}
    </div>
  );
}
