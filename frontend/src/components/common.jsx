import React from "react";
import Icon from "./Icon";
import { stateNames, taskNames } from "../lib/catalog";
export function StatusTag({ status }) {
  return (
    <span className={"status-tag " + status}>
      <i />
      {stateNames[status] || taskNames[status] || status}
    </span>
  );
}
export function FileMark({ type }) {
  return (
    <span className={"file-mark " + (type || "reference")}>
      <Icon name="file" size={23} />
    </span>
  );
}
export function InfoEmpty({ title, description, action }) {
  return (
    <div className="info-empty">
      <span className="empty-glyph">
        <Icon name="book" size={30} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
