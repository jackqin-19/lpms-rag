import React from "react";
import AnswerMarkdown from "./AnswerMarkdown";

export default function EvidenceText({ item, markdown = false, excerpts = [], occurrence = 0 }) {
  const content = item.content || "";
  if (item.unit_metadata?.entity_type === "table") {
    const [caption, header, ...rows] = content.trim().split(/\r?\n/);
    const cells = (line) => line.split("|").map((cell) => cell.trim());
    const columns = cells(header || "");
    const values = rows.map(cells);
    if (columns.length > 1 && columns.every(Boolean) && values.length &&
        values.every((row) => row.length === columns.length)) {
      return (
        <div className="evidence-table" tabIndex={0} role="region" aria-label={caption}>
          <table>
            <caption>{caption}</caption>
            <thead><tr>{columns.map((column, i) => <th scope="col" key={i}>{column}</th>)}</tr></thead>
            <tbody>{values.map((row, i) => {
              const identifiers = row.filter((cell, j) =>
                /^(变量|位号|测点(?:编号|编码|代号)?|编号|标识|tag|variable|id)$/i.test(columns[j]) &&
                /^(?=.*[a-z])(?=.*\d)[a-z\d]+(?:[-_][a-z\d]+)*$/i.test(cell));
              const mentions = (excerpt) => (excerpt?.match(/[a-z\d]+(?:[-_][a-z\d]+)*/gi) || [])
                .some((token) => identifiers.includes(token));
              const matched = excerpts.some(mentions);
              return <tr key={i} className={matched ? "matched-source-row" : undefined}
                data-citation-row={mentions(excerpts[occurrence]) ? "target" : undefined}>
                {row.map((value, j) => <td key={j}>{value}</td>)}
              </tr>;
            })}</tbody>
          </table>
        </div>
      );
    }
  }
  return markdown ? <AnswerMarkdown text={content} /> : <p>{content}</p>;
}
