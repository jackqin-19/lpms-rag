import React from "react";
import { Input, Tag } from "antd";

import Icon from "../components/Icon";

const { TextArea } = Input;
export default function Settings({ status }) {
  return (
    <div className="settings-layout">
      <section className="panel">
        <div className="section-title">
          <h2>本地模型连接</h2>
          <span className="local-pill">
            <span className="online-dot" />
            已配置
          </span>
        </div>
        <p className="settings-intro">
          回答模型与向量模型分别接入。后续对接自研模型时，保留资料、引用和评测协议。
        </p>
        <div className="connection-block">
          <span className="connection-icon">
            <Icon name="pulse" size={24} />
          </span>
          <div>
            <small>回答模型</small>
            <h3>{status.llm_model}</h3>
            <p>{status.llm_url}</p>
          </div>
          <Tag>本地推理</Tag>
        </div>
        <div className="connection-block">
          <span className="connection-icon">
            <Icon name="grid" size={24} />
          </span>
          <div>
            <small>文本向量模型</small>
            <h3>{status.embedding_model}</h3>
            <p>{status.embedding_device} · 独立于回答模型</p>
          </div>
          <Tag>{status.embedded} 个已编码</Tag>
        </div>
        <div className="settings-note">
          <Icon name="shield" />
          <p>
            当前配置用于本机验证，尚未接入你们自研的10B模型或真实监测接口。接口兼容时调整回答模型地址与名称；更换向量权重需要重建索引。
          </p>
        </div>
      </section>
      <section className="panel stack-panel">
        <div className="section-title">
          <h2>工作区基础服务</h2>
          <span className="subtle-label">LOCAL STACK</span>
        </div>
        {[
          [
            "后端框架",
            `Django ${status.stack.django} + DRF ${status.stack.drf}`,
          ],
          ["数据库", `PostgreSQL ${status.database_version}`],
          ["前端框架", `React ${status.stack.react}`],
          ["构建工具", `Vite ${status.stack.vite}`],
          ["界面组件", `Ant Design ${status.stack.antd}`],
        ].map(([name, value]) => (
          <div className="stack-row" key={name}>
            <span>{name}</span>
            <strong>{value}</strong>
          </div>
        ))}
        <p className="small-note">
          当前向量保存在PostgreSQL中，应用执行精确余弦检索；尚未启用pgvector近似索引。生产身份、权限与部署参数需对接采购方环境。
        </p>
      </section>
    </div>
  );
}
