import React, { useId, useRef } from "react";

// Native overflow avoids measuring and repeatedly resizing the drawer's tabs.
export default function DocumentTabs({ activeKey, onChange, items }) {
  const id = useId();
  const buttons = useRef(new Map());
  const select = (key) => {
    onChange(key);
    const button = buttons.current.get(key);
    button?.focus();
    button?.scrollIntoView({ block: "nearest", inline: "nearest" });
  };
  return (
    <div className="document-tabs">
      <div role="tablist" aria-label="资料内容" className="document-tab-list">
        {items.map((item, index) => (
          <button
            type="button"
            role="tab"
            key={item.key}
            id={`${id}-tab-${item.key}`}
            aria-controls={`${id}-panel-${item.key}`}
            aria-selected={activeKey === item.key}
            tabIndex={activeKey === item.key ? 0 : -1}
            ref={(button) => {
              if (button) buttons.current.set(item.key, button);
              else buttons.current.delete(item.key);
            }}
            onClick={() => select(item.key)}
            onKeyDown={(event) => {
              const target = {
                ArrowRight: (index + 1) % items.length,
                ArrowLeft: (index + items.length - 1) % items.length,
                Home: 0,
                End: items.length - 1,
              }[event.key];
              if (target === undefined) return;
              event.preventDefault();
              select(items[target].key);
            }}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div
        role="tabpanel"
        id={`${id}-panel-${activeKey}`}
        aria-labelledby={`${id}-tab-${activeKey}`}
        tabIndex={0}
      >
        {items.find((item) => item.key === activeKey)?.children}
      </div>
    </div>
  );
}
