import React from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

export default function AnswerMarkdown({
  text = "",
  evidence = [],
  onCitation,
}) {
  const ids = new Set(evidence.map((row) => row.citation));
  const prepared = text
    .split(/(```[\s\S]*?(?:```|$))/g)
    .map((part, i) =>
      i % 2
        ? part
        : part.replace(/\[(E\d+)\]/g, (raw, id) =>
            ids.has(id) ? `[${id}](#cite-${id})` : raw,
          ),
    )
    .join("");
  return (
    <div className="answer-markdown">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          img: ({ alt }) => (
            <span>{alt ? `[图片：${alt}]` : "[图片链接未自动加载]"}</span>
          ),
          a: ({ href, children }) =>
            href?.startsWith("#cite-") ? (
              <button
                className="inline-citation"
                data-citation={href.slice(6)}
                onClick={(event) => {
                  const button = event.currentTarget;
                  const same = [...button.closest(".answer-markdown").querySelectorAll("button[data-citation]")]
                    .filter((other) => other.dataset.citation === button.dataset.citation);
                  onCitation?.(button.dataset.citation, same.indexOf(button));
                }}
              >
                {children}
              </button>
            ) : (
              <a href={href} target="_blank" rel="noreferrer noopener">
                {children}
              </a>
            ),
          table: ({ children }) => (
            <div className="markdown-table">
              <table>{children}</table>
            </div>
          ),
        }}
      >
        {prepared}
      </Markdown>
    </div>
  );
}
