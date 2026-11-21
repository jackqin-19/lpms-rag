import React, { useRef } from "react";

export default function PanelResizeHandle({ value, onChange }) {
  const start = useRef(null);
  return (
    <div
      className="panel-resize-handle"
      role="separator"
      aria-label="调整原文面板宽度"
      aria-orientation="vertical"
      aria-valuemin={300}
      aria-valuemax={520}
      aria-valuenow={value}
      tabIndex={0}
      title="左右拖动调整宽度，也可用左右方向键"
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        event.preventDefault();
        event.currentTarget.setPointerCapture(event.pointerId);
        start.current = { x: event.clientX, width: value };
      }}
      onPointerMove={(event) => {
        if (start.current)
          onChange(start.current.width + start.current.x - event.clientX);
      }}
      onLostPointerCapture={() => {
        start.current = null;
      }}
      onPointerUp={(event) => {
        start.current = null;
        if (event.currentTarget.hasPointerCapture(event.pointerId))
          event.currentTarget.releasePointerCapture(event.pointerId);
      }}
      onKeyDown={(event) => {
        if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
          event.preventDefault();
          onChange(
            event.key === "Home"
              ? 300
              : event.key === "End"
                ? 520
                : value + (event.key === "ArrowLeft" ? 20 : -20),
          );
        }
      }}
    />
  );
}
