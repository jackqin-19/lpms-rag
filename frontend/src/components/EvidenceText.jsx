import React from "react";
import AnswerMarkdown from "./AnswerMarkdown";

export default function EvidenceText({ item, markdown = false }) {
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
            <tbody>{values.map((row, i) => <tr key={i}>{row.map((value, j) => <td key={j}>{value}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
    }
  }
  return markdown ? <AnswerMarkdown text={content} /> : <p>{content}</p>;
}
