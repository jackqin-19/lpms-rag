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
            选择新增资料或更新已有资料，上传原件并填写版本，分类可多选或留空。系统在后台读取文字和分段。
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
        待检查＝尚未用于问答；已启用＝未暂停片段可用于文字检索；语义检索另看准备状态。历史版本已被替换；已停用不删除原件。
      </p>
    </details>
  );
}
