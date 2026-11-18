import React from "react";
import { Input } from "antd";
import { domains, typeNames, langNames } from "../lib/catalog";
import Icon from "../components/Icon";
import { StatusTag, FileMark, InfoEmpty } from "../components/common";
const { TextArea } = Input;
export default function Overview({
  status,
  currentDocs,
  navigate,
  setDomain,
  openDetail,
}) {
  return (
    <>
      <section className="overview-hero">
        <div className="hero-copy">
          <span className="hero-kicker">
            <i />
            PROFESSIONAL KNOWLEDGE, TRACEABLE EVIDENCE
          </span>
          <h2>
            连接专业知识，
            <br />
            让每个判断有据可循<span>。</span>
          </h2>
          <p>
            面向核电一回路关键设备，建设中英文专业资料库。
            <br />
            从原件、知识条目到回答引用，保留每一步出处。
          </p>
          <button className="hero-ask" onClick={() => navigate("ask")}>
            <Icon name="search" size={19} />
            <span>开始一个有出处的专业问题</span>
            <span className="hero-enter">
              <Icon name="arrow" size={18} />
            </span>
          </button>
        </div>
        <div className="hero-graphic" aria-hidden="true">
          <div className="hero-orbit orbit-one" />
          <div className="hero-orbit orbit-two" />
          <div className="graphic-doc doc-back">
            <i />
            <i />
            <i />
          </div>
          <div className="graphic-doc doc-front">
            <span>
              <Icon name="book" size={27} />
            </span>
            <i />
            <i />
            <i />
            <b>
              <Icon name="check" size={12} />
              有源可查
            </b>
          </div>
          <div className="graphic-label label-a">SOURCE</div>
          <div className="graphic-label label-b">KNOWLEDGE</div>
          <div className="graphic-label label-c">EVIDENCE</div>
          <div className="graphic-node node-a" />
          <div className="graphic-node node-b" />
        </div>
      </section>
      <div className="stats-grid">
        {[
          {
            label: "专业资料",
            value: status.documents,
            unit: "份",
            note: `${status.published} 份已发布 · ${status.pending_review} 个版本待核对`,
            icon: "book",
          },
          {
            label: "知识单元",
            value: status.chunks,
            unit: "个",
            note: `${status.embedded} 个已建立语义索引`,
            icon: "grid",
          },
          {
            label: "中文正文",
            value: status.body_han_chars,
            unit: "字",
            note: "当前发布内容 · 去重统计",
            icon: "file",
          },
          {
            label: "可检索方向",
            value: status.directions.filter((d) => d.published > 0).length,
            unit: "/ 4",
            note: "其他方向继续补充专业原文",
            icon: "pulse",
          },
        ].map((s, i) => (
          <div className="stat-card" key={s.label}>
            <div className="stat-label">
              {s.label}
              <span>
                <Icon name={s.icon} size={17} />
              </span>
            </div>
            <div className="stat-value">
              {s.value.toLocaleString()}
              <small>{s.unit}</small>
            </div>
            <div className="stat-note">
              {i === 1 && <i className="tiny-dot" />}
              {s.note}
            </div>
          </div>
        ))}
      </div>
      <section className="section-block">
        <div className="section-title">
          <div>
            <h2>四类设备，一个知识工作空间</h2>
            <p>围绕设备监测与故障诊断组织资料，保留来源与适用条件。</p>
          </div>
          <span className="subtle-label">RESEARCH DIRECTIONS</span>
        </div>
        <div className="direction-grid">
          {domains.map((d, i) => {
            const actual = status.directions.find((x) => x.key === d.key);
            return (
              <button
                key={d.key}
                className={"direction-card " + d.key}
                onClick={() => {
                  setDomain(d.key);
                  navigate("library");
                }}
              >
                <div className="direction-top">
                  <span className="direction-icon">
                    <Icon name={d.icon} size={25} />
                  </span>
                  <span className="direction-number">0{i + 1}</span>
                </div>
                <h3>{d.label}</h3>
                <small>{d.en}</small>
                <div className="direction-description">{actual?.subtitle}</div>
                <div className="direction-footer">
                  <span>
                    {actual?.published ? (
                      <>
                        <b>{actual.published}</b> 份可检索 <i>·</i>{" "}
                        {actual.chunks} 个知识单元
                      </>
                    ) : actual?.drafts ? (
                      <>
                        <b>{actual.drafts}</b> 个版本待核对
                      </>
                    ) : (
                      "待补充专业资料"
                    )}
                  </span>
                  <Icon name="arrow" size={17} />
                </div>
              </button>
            );
          })}
        </div>
      </section>
      <div className="overview-lower">
        <section className="panel recent-docs">
          <div className="section-title">
            <h2>近期专业资料</h2>
            <button
              className="text-link"
              onClick={() => {
                setDomain("");
                navigate("library");
              }}
            >
              全部资料 <Icon name="arrow" size={15} />
            </button>
          </div>
          {currentDocs.slice(0, 4).map((d) => (
            <button
              className="recent-doc-row"
              key={d.id}
              onClick={() => openDetail(d.id)}
            >
              <FileMark type={d.metadata.material_type} />
              <span>
                <strong>{d.title}</strong>
                <small>
                  {typeNames[d.metadata.material_type] || "专业参考"} <b>·</b>{" "}
                  {langNames[d.metadata.language] || "中文"} <b>·</b> {d.chunks}{" "}
                  个单元
                </small>
              </span>
              <StatusTag status={d.status} />
            </button>
          ))}
          {!currentDocs.length && (
            <InfoEmpty
              title="从一份专业原文开始"
              description="导入并核对资料后，在这里查看知识建设进展。"
            />
          )}
        </section>
        <section className="panel collection-note">
          <div className="section-title">
            <h2>资料建设原则</h2>
            <Icon name="shield" size={19} />
          </div>
          <div className="principle">
            <span>01</span>
            <div>
              <h4>专业相关，优先原文</h4>
              <p>
                开放文献、专利说明书、公开设计报告，以及获准使用的出版著作。
              </p>
            </div>
          </div>
          <div className="principle">
            <span>02</span>
            <div>
              <h4>先核对，再发布</h4>
              <p>
                登记语言、设备方向、来源与适用条件。公开可访问不等于已确认本项目适用。
              </p>
            </div>
          </div>
          <div className="principle">
            <span>03</span>
            <div>
              <h4>回答回到证据</h4>
              <p>
                引用关联明确版本、页码与段号。资料缺失时如实说明，不补造工程结论。
              </p>
            </div>
          </div>
          <div className="quality-foot">
            验收合格登记{" "}
            <b>{status.qualified_body_han_chars.toLocaleString()} 字</b>
            <span>与可检索正文分别记录</span>
          </div>
        </section>
      </div>
    </>
  );
}
