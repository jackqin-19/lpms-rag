import React, { useState } from "react";
import { Button, Alert } from "antd";
import Icon from "../components/Icon";
import { api } from "../lib/api";
export default function Settings({ status }) {
  const [testing, setTesting] = useState(false),
    [test, setTest] = useState(null);
  const check = async () => {
    setTesting(true);
    try {
      setTest(await api("model-test", {}));
    } catch (e) {
      setTest({ connected: false, detail: e.message });
    } finally {
      setTesting(false);
    }
  };
  return (
    <div className="settings-layout">
      <section className="panel model-panel">
        <div className="section-title">
          <h2>回答模型</h2>
          <span className="neutral-tag">独立模型适配器</span>
        </div>
        <div className="model-identity">
          <span className="connection-icon">
            <Icon name="chat" size={25} />
          </span>
          <div>
            <h3>{status.llm_model}</h3>
            <p>OpenAI 兼容文本接口</p>
          </div>
        </div>
        <dl className="configuration-list">
          <div>
            <dt>服务地址</dt>
            <dd>{status.llm_url}</dd>
          </div>
          <div>
            <dt>接入方式</dt>
            <dd>文本对话 · 支持兼容服务的流式回答</dd>
          </div>
          <div>
            <dt>配置来源</dt>
            <dd>本机 config.json 的 llm 配置</dd>
          </div>
        </dl>
        <div className="model-test-row">
          <span>测试当前模型能否正常返回回答</span>
          <Button
            loading={testing}
            onClick={check}
            icon={<Icon name="pulse" size={15} />}
          >
            测试连接
          </Button>
        </div>
        {test && (
          <Alert
            type={test.connected ? "success" : "error"}
            showIcon
            title={
              test.connected
                ? `连接测试完成 · ${test.elapsed_seconds}s`
                : test.detail
            }
            description={test.connected ? test.reply : undefined}
          />
        )}
        <div className="settings-note">
          <Icon name="link" size={18} />
          <p>
            后续接入自研模型时，修改回答模型地址与名称即可进行联调。无需工具调用能力，也不需要重新编码文献；流式接口与上下文长度需按实际服务核对。
          </p>
        </div>
      </section>
      <section className="panel model-panel">
        <div className="section-title">
          <h2>向量模型</h2>
          <span className="neutral-tag">检索专用</span>
        </div>
        <div className="model-identity">
          <span className="connection-icon">
            <Icon name="grid" size={25} />
          </span>
          <div>
            <h3>{status.embedding_model}</h3>
            <p>{status.embedding_device} · 与回答模型分别配置</p>
          </div>
        </div>
        <dl className="configuration-list">
          <div>
            <dt>已编码单元</dt>
            <dd>{status.embedded.toLocaleString()} 个</dd>
          </div>
          <div>
            <dt>索引存储</dt>
            <dd>PostgreSQL · 精确余弦检索</dd>
          </div>
          <div>
            <dt>配置来源</dt>
            <dd>本机 config.json 的 embedding 配置</dd>
          </div>
        </dl>
        <div className="settings-note">
          <Icon name="book" size={18} />
          <p>
            更换回答模型保留现有索引。更换向量模型权重时，需要更新索引版本并重新编码。
          </p>
        </div>
      </section>
      <section className="panel runtime-panel">
        <div className="section-title">
          <h2>应用信息</h2>
          <span>本地公开文献问答工作区</span>
        </div>
        <div className="runtime-grid">
          {[
            ["后端", `Django ${status.stack.django} + DRF ${status.stack.drf}`],
            ["数据库", `PostgreSQL ${status.database_version}`],
            ["前端", `React ${status.stack.react}`],
            ["构建", `Vite ${status.stack.vite}`],
            ["组件", `Ant Design ${status.stack.antd}`],
            ["版本", "0.4 · 会话与流式工作区"],
          ].map(([k, v]) => (
            <div key={k}>
              <span>{k}</span>
              <strong>{v}</strong>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
