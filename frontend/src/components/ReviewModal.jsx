import React from "react";
import { Input, Form, Checkbox, Modal, Collapse, Alert } from "antd";

const { TextArea } = Input;

export default function ReviewModal({
  reviewOpen,
  setReviewOpen,
  reviewing,
  publish,
  reviewForm,
  detail,
}) {
  return (
    <Modal
      title={detail?.published ? "补充资料检查记录" : "确认让问答使用这份资料"}
      open={reviewOpen}
      onCancel={() => setReviewOpen(false)}
      confirmLoading={reviewing}
      onOk={publish}
      okText={detail?.published ? "保存记录" : "确认启用检索"}
      cancelText="取消"
    >
      <p className="drawer-intro">
        {detail?.published
          ? "当前版本已经启用，本次补充检查说明。"
          : `即将启用：${detail?.version || "当前版本"}。同一资料的旧版本会停止检索，历史原件继续保留。`}
      </p>
      <ol className="review-checklist">
        <li>打开原件，确认读取文字没有明显缺行或乱码。</li>
        <li>查看问答检索片段，重点检查数字、条件、页码和段号。</li>
        <li>确认资料来源可使用，把检查范围和保留问题记在下面。</li>
      </ol>
      {!!detail?.warnings?.length && (
        <Alert
          type="warning"
          title={`有 ${detail.warnings.length} 条解析提示，请先在“文件读取结果”中查看。`}
        />
      )}
      <Form form={reviewForm} layout="vertical">
        <Form.Item
          name="acknowledge"
          valuePropName="checked"
          rules={[
            {
              validator: (_, v) =>
                v
                  ? Promise.resolve()
                  : Promise.reject(Error("请先核对原件并确认")),
            },
          ]}
        >
          <Checkbox>我已完成上述检查，并查看解析提示</Checkbox>
        </Form.Item>
        <Form.Item
          name="note"
          label="检查说明"
          rules={[
            ({ getFieldValue }) => ({
              validator: (_, value) =>
                getFieldValue("qualified") && !value?.trim()
                  ? Promise.reject(Error("登记合格正文时请填写专业核对依据"))
                  : Promise.resolve(),
            }),
          ]}
        >
          <TextArea
            rows={3}
            maxLength={1000}
            placeholder="例如：检查了第2—5页文字和段号；公式尚未核对，仅保留原页供查看。请按实际检查情况填写。"
          />
        </Form.Item>
        <Collapse
          ghost
          items={[
            {
              key: "qualification",
              label: "验收正文登记（普通试用无需设置）",
              forceRender: true,
              children: (
                <>
                  <p className="small-note">
                    仅在已有专业核对依据时登记。让资料参与问答，不需要勾选此项。
                  </p>
                  <Form.Item name="qualified" valuePropName="checked">
                    <Checkbox>登记为合格验收正文，依据已写入检查说明</Checkbox>
                  </Form.Item>
                </>
              ),
            },
          ]}
        />
      </Form>
      <p className="small-note">
        启用后先支持文字检索，后台会自动准备语义检索，可在“处理任务”查看进度。启用不代表采购方验收合格。
      </p>
    </Modal>
  );
}
