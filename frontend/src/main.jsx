import React from "react";
import { createRoot } from "react-dom/client";
import { ConfigProvider, App as AntApp } from "antd";
import zhCN from "antd/locale/zh_CN";
import Workspace from "./app/Workspace";
import ErrorBoundary from "./components/ErrorBoundary";
import "antd/dist/reset.css";
import "./styles.css";
createRoot(document.getElementById("root")).render(
  <ConfigProvider
    locale={zhCN}
    theme={{
      token: {
        colorPrimary: "#207c72",
        colorInfo: "#207c72",
        colorSuccess: "#207c72",
        colorText: "#243b47",
        colorTextSecondary: "#78858a",
        colorBorder: "#e0e6e1",
        borderRadius: 8,
        fontFamily:
          '"Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif',
        fontSize: 14,
        controlHeight: 38,
      },
      components: {
        Table: { headerBg: "#f8faf7", cellPaddingBlock: 18 },
        Drawer: { paddingLG: 28 },
        Button: { primaryShadow: "none" },
        Tabs: { titleFontSize: 14 },
      },
    }}
  >
    <AntApp>
      <ErrorBoundary>
        <Workspace />
      </ErrorBoundary>
    </AntApp>
  </ConfigProvider>,
);
