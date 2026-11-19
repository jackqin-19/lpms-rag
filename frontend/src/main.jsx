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
        colorPrimary: "#167568",
        colorInfo: "#167568",
        colorSuccess: "#167568",
        colorText: "#243447",
        colorTextSecondary: "#69788a",
        colorBorder: "#dfe6ec",
        borderRadius: 6,
        fontFamily:
          '"Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif',
        fontSize: 14,
        controlHeight: 36,
      },
      components: {
        Table: { headerBg: "#f8fafc", cellPaddingBlock: 14 },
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
