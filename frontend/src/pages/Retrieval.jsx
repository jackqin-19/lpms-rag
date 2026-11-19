import React, { useState } from "react";
import { Button, Input, Select, Alert, Spin } from "antd";
import { api } from "../lib/api";
import { domains } from "../lib/catalog";
import Icon from "../components/Icon";
export default function Retrieval({ openDetail }) {
  const [question, setQuestion] = useState("");
  const [domain, setDomain] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const search = async () => {
    if (!question.trim() || loading) return;
    setLoading(true);
    setError("");
    try {
      setResult(
        await api("retrieve", {
          question,
          knowledge_filters: { domain },
          generate: false,
        }),
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };
  return (
    <div className="retrieval-page">
      <section className="panel retrieval-query">
        <div className="section-title">
          <h2>检查检索结果</h2>
          <span className="neutral-tag">不调用回答模型</span>
        </div>
        <p className="section-description">
          先确认正确原文能否找到，再判断模型回答是否准确。分数表示检索相关性，不代表工程可信度。
        </p>
        <Input.TextArea
          aria-label="检索测试问题"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          rows={3}
          maxLength={1500}
          placeholder="输入文献编号、术语或实际业务问题…"
        />
        <div className="retrieval-query-footer">
          <Select
            aria-label="检索设备方向"
            value={domain}
            onChange={setDomain}
            options={[
              { value: "", label: "全部设备方向" },
              ...domains.map((d) => ({ value: d.key, label: d.label })),
            ]}
          />
          <Button
            type="primary"
            loading={loading}
            disabled={!question.trim()}
            onClick={search}
            icon={<Icon name="search" size={16} />}
          >
            开始检索
          </Button>
        </div>
      </section>
      {error && <Alert title={error} type="error" showIcon />}
      {loading ? (
        <div className="panel retrieval-wait">
          <Spin />
          <p>正在检索公开资料…</p>
        </div>
      ) : result ? (
        <section className="panel retrieval-results">
          <div className="section-title">
            <h2>
              检索结果{" "}
              <span className="count-badge">{result.evidence.length}</span>
            </h2>
            <span>{result.stats.elapsed_seconds}s</span>
          </div>
          <div className="result-metrics">
            <span>
              关键词候选 <b>{result.stats.lexical_candidates || 0}</b>
            </span>
            <span>
              语义候选 <b>{result.stats.semantic_candidates || 0}</b>
            </span>
            <span>
              保留证据 <b>{result.evidence.length}</b>
            </span>
          </div>
          {!result.evidence.length && (
            <div className="empty-state">
              <Icon name="search" size={25} />
              <h3>未找到可用原文</h3>
              <p>{result.answer}</p>
            </div>
          )}
          {result.evidence.map((e, i) => (
            <article className="retrieval-result" key={e.citation}>
              <div className="result-rank">
                {String(i + 1).padStart(2, "0")}
              </div>
              <div>
                <div className="result-title">
                  <button onClick={() => openDetail(e.doc_id)}>
                    {e.title}
                  </button>
                  <span className="neutral-tag">{e.version}</span>
                </div>
                <p className="source-location">{e.location}</p>
                <p className="retrieval-original">{e.content}</p>
                <div className="source-actions">
                  <button onClick={() => openDetail(e.doc_id)}>
                    查看资料与版本
                  </button>
                  <a
                    href={"/api/original/" + e.doc_id}
                    target="_blank"
                    rel="noreferrer"
                  >
                    打开原件
                  </a>
                </div>
              </div>
            </article>
          ))}
          {(result.notices || []).map((n, i) => (
            <p className="small-note" key={i}>
              {n.message}
            </p>
          ))}
        </section>
      ) : (
        <div className="retrieval-empty">
          <Icon name="search" size={32} />
          <h3>用真实问题检查原文命中</h3>
          <p>
            这里展示真实检索结果，便于区分资料缺失、检索偏差与模型表达问题。
          </p>
          <button onClick={() => setQuestion("CN107544337B说明书[0047]")}>
            试试精确段落：CN107544337B [0047] <Icon name="arrow" size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
