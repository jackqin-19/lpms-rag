import React from "react";

export default function DocumentWorkflow() {
  return (
    <details className="document-workflow">
      <summary>
        <strong>资料怎么用于问答？</strong>
        <span>导入文件 → 检查内容 → 启用检索</span>
        <small>查看 / 收起用法</small>
      </summary>
      <div className="workflow-steps">
        <div>
          <b>01　导入文件</b>
          <p>
            上传公开或已获准使用的资料，填写方向、语言和版本标识。系统在后台读取和分段。
          </p>
        </div>
        <div>
          <b>02　检查内容</b>
          <p>
            从“处理任务”打开整理结果，对照原件检查文字、数字和出处。有问题时先保留为待检查。
          </p>
        </div>
        <div>
          <b>03　启用检索</b>
          <p>
            点击“检查完成，启用检索”。系统自动准备语义检索；之后可在问答中试问。
          </p>
        </div>
      </div>
      <p className="workflow-status-help">
        <b>状态怎么看：</b>
        待检查＝尚未用于问答；可检索＝当前启用；历史版本＝已被新版本替换；已停用＝主动停止使用。停用不会删除原件。
      </p>
    </details>
  );
}
