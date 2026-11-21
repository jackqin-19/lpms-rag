import React, { useEffect } from "react";
import { Modal, Form, Input, Select, Collapse } from "antd";
import { domains, typeNames } from "../lib/catalog";

export default function MetadataEditor({
  document,
  open,
  onCancel,
  onSave,
  saving,
}) {
  const [form] = Form.useForm();
  useEffect(() => {
    if (!open || !document) return;
    form.resetFields();
    const metadata = document.metadata || {};
    form.setFieldsValue({
      title: document.title,
      version: document.version,
      domain: metadata.domain || "unassigned",
      language: metadata.language || "unknown",
      material_type: metadata.material_type || "reference",
      source_url: metadata.source_url || "",
      publisher: metadata.publisher || "",
      scope: metadata.scope || "",
      usage_note: metadata.usage_note || "",
      access_status: metadata.access_status || "unconfirmed",
      equipment: document.equipment === "*" ? "" : document.equipment,
      condition: document.condition === "*" ? "" : document.condition,
    });
  }, [open, document?.id]);
  return (
    <Modal
      title="修改资料登记信息"
      open={open}
      onCancel={() => !saving && onCancel()}
      width={650}
      style={{ top: 24 }}
      styles={{
        body: {
          maxHeight: "calc(100dvh - 190px)",
          overflowY: "auto",
          paddingRight: 6,
        },
      }}
      confirmLoading={saving}
      okText="保存为待检查版本"
      cancelText="取消"
      onOk={() =>
        form
          .validateFields()
          .then(onSave)
          .catch(() => {})
      }
    >
      <p className="drawer-intro">
        无需重新上传原件。保存后生成待检查版本，当前已启用版本继续使用；原件和正文保留。
      </p>
      <Form form={form} layout="vertical">
        <Form.Item
          name="title"
          label="资料名称"
          rules={[{ required: true, message: "请填写资料名称" }]}
        >
          <Input maxLength={240} />
        </Form.Item>
        <div className="form-two">
          <Form.Item
            name="version"
            label="版本标识 / 公开号"
            rules={[{ required: true, message: "请填写版本标识" }]}
          >
            <Input maxLength={120} />
          </Form.Item>
          <Form.Item name="domain" label="专业方向">
            <Select
              options={[
                ...domains.map((item) => ({
                  value: item.key,
                  label: item.label,
                })),
                { value: "unassigned", label: "待归类" },
              ]}
            />
          </Form.Item>
          <Form.Item name="language" label="正文语言">
            <Select
              options={[
                { value: "zh", label: "中文" },
                { value: "en", label: "English" },
                { value: "bilingual", label: "中英双语" },
                { value: "unknown", label: "待登记" },
              ]}
            />
          </Form.Item>
          <Form.Item name="material_type" label="资料类型">
            <Select
              options={Object.entries(typeNames).map(([value, label]) => ({
                value,
                label,
              }))}
            />
          </Form.Item>
        </div>
        <Form.Item name="source_url" label="原始来源链接">
          <Input maxLength={2000} placeholder="期刊或专利原始发布页面" />
        </Form.Item>
        <Form.Item name="access_status" label="资料使用范围">
          <Select
            options={[
              { value: "publicly_available", label: "公开可获取" },
              { value: "authorized", label: "已获准使用" },
              { value: "unconfirmed", label: "使用范围待核对" },
            ]}
          />
        </Form.Item>
        <Collapse
          ghost
          items={[
            {
              key: "more",
              label: "作者、设备与适用条件",
              forceRender: true,
              children: (
                <>
                  <Form.Item name="publisher" label="发布单位 / 作者">
                    <Input maxLength={200} />
                  </Form.Item>
                  <div className="form-two">
                    <Form.Item name="equipment" label="原文适用设备">
                      <Input maxLength={120} placeholder="未知可留空" />
                    </Form.Item>
                    <Form.Item name="condition" label="原文适用工况">
                      <Input maxLength={120} placeholder="未知可留空" />
                    </Form.Item>
                  </div>
                  <Form.Item name="scope" label="收录内容、适用范围与限制">
                    <Input.TextArea rows={3} maxLength={1200} />
                  </Form.Item>
                  <Form.Item name="usage_note" label="使用与授权说明">
                    <Input.TextArea rows={2} maxLength={600} />
                  </Form.Item>
                </>
              ),
            },
          ]}
        />
        <Form.Item name="note" label="本次修改说明（选填）">
          <Input maxLength={600} placeholder="例如：修正来源链接及资料分类" />
        </Form.Item>
      </Form>
    </Modal>
  );
}
