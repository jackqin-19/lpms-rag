import React from "react";
import { Button } from "antd";

export default class ErrorBoundary extends React.Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed)
      return (
        <main className="page-loading" role="alert">
          <h1>页面暂时无法显示</h1>
          <p>请重新加载工作区后继续。已入库资料可在文献资源中查看。</p>
          <Button type="primary" onClick={() => window.location.reload()}>
            重新加载工作区
          </Button>
        </main>
      );
    return this.props.children;
  }
}
