import React from "react";
import { Input, Form, Checkbox, Modal } from "antd";

import Icon from "./Icon";

const { TextArea } = Input;

export default function ReviewModal({
  reviewOpen,
  setReviewOpen,
  reviewing,
  publish,
  reviewForm,
}) {
  return (
    <Modal
      title="核对并发布资料"
      open={reviewOpen}
      onCancel={() => setReviewOpen(false)}
      confirmLoading={reviewing}
      onOk={publish}
      okText="保存并发布"
      cancelText="取消"
    >
      <p className="drawer-intro">
        发布后参与检索，并替代同一资料的旧发布版本。历史原件继续保留。
      </p>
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
          <Checkbox>已对照原件核对正文、定位与解析提示</Checkbox>
        </Form.Item>
        <Form.Item name="note" label="核对记录">
          <TextArea
            rows={3}
            maxLength={1000}
            placeholder="记录核对范围、适用条件与保留的问题"
          />
        </Form.Item>
        <Form.Item name="qualified" valuePropName="checked">
          <Checkbox>登记为合格验收正文（需填写核对依据）</Checkbox>
        </Form.Item>
      </Form>
      <p className="small-note">
        本机发布操作不能代替采购方验收或专业适用性审定。
      </p>
    </Modal>
  );
}
