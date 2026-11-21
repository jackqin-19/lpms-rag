import React from "react";
import {
  Button,
  Input,
  Select,
  Drawer,
  Form,
  Upload,
  Collapse,
  Alert,
  Radio,
} from "antd";
import { domains, typeNames } from "../lib/catalog";
import Icon from "./Icon";

const { TextArea } = Input;

export default function ImportDrawer({
  uploadOpen,
  uploading,
  setUploadOpen,
  importFile,
  files,
  setFiles,
  message,
  uploadForm,
  documents,
  uploadMode,
  uploadTarget,
  changeUploadMode,
  chooseUploadTarget,
}) {
  const sources = [
    ...new Map(
      (documents || []).map((item) => [item.source_id, item]).reverse(),
    ).values(),
  ];
  const target = sources.find((item) => item.source_id === uploadTarget);
  const existing = documents?.find(
    (document) =>
      (document.source_filename || document.filename).toLowerCase() ===
      files[0]?.name.toLowerCase(),
  );
  return (
    <Drawer
      title={
        <div className="drawer-title">
          <span className="eyebrow">IMPORT DOCUMENT</span>
          <h2>{uploadMode === "update" ? "上传资料新版" : "导入专业资料"}</h2>
        </div>
      }
      open={uploadOpen}
      onClose={() => !uploading && setUploadOpen(false)}
      width={590}
      footer={
        <div className="drawer-footer">
          <span>上传后会打开处理任务，完成后再检查内容</span>
          <Button
            type="primary"
            loading={uploading}
            disabled={
              (uploadMode === "update" && !uploadTarget) ||
              (uploadMode === "new" && !!files.length && !!existing)
            }
            onClick={importFile}
          >
            开始整理 <Icon name="arrow" size={16} />
          </Button>
        </div>
      }
    >
      <p className="drawer-intro">
        先上传原件，再检查整理结果，最后决定是否让问答使用。上传不会直接启用资料。
      </p>
      <div className="import-target-choice">
        <Radio.Group
          aria-label="资料导入方式"
          value={uploadMode}
          onChange={(event) => changeUploadMode(event.target.value)}
          options={[
            { value: "new", label: "新增一份资料" },
            { value: "update", label: "更新已有资料" },
          ]}
        />
        {uploadMode === "update" && (
          <>
            <Select
              aria-label="要更新的资料"
              value={uploadTarget || undefined}
              placeholder="选择要上传新版的资料"
              showSearch
              optionFilterProp="label"
              onChange={(value) => chooseUploadTarget(value)}
              options={sources.map((item) => ({
                value: item.source_id,
                label: `${item.title} · ${item.source_filename || item.filename}`,
              }))}
            />
            <p className="small-note">
              新版绑定到所选资料，文件可以改名。沿用分类供参考，适用范围和使用条件请按新文件确认。
            </p>
          </>
        )}
      </div>
      <Upload.Dragger
        className="import-dropzone"
        height={150}
        accept=".pdf,.docx,.txt,.md"
        maxCount={1}
        beforeUpload={(file) => {
          if (!/\.(pdf|docx|txt|md)$/i.test(file.name)) {
            message.error("请选择PDF、DOCX、TXT或MD文件");
            return Upload.LIST_IGNORE;
          }
          if (file.size > 20_000_000) {
            message.error("单文件上限20MB");
            return Upload.LIST_IGNORE;
          }
          setFiles([file]);
          return false;
        }}
        onRemove={() => setFiles([])}
        fileList={files}
      >
        <div className="upload-glyph">
          <Icon name="upload" size={29} />
        </div>
        <h3>点击选择，或将文件拖到这里</h3>
        <p>PDF / DOCX / TXT / MD · 单文件不超过20MB</p>
      </Upload.Dragger>
      {!!files.length && (
        <Alert
          className="import-source-match"
          type={uploadMode === "new" && existing ? "warning" : "info"}
          title={
            uploadMode === "update"
              ? `将保存到：${target?.title || "请先选择已有资料"}`
              : existing
                ? "已有同名资料，请明确选择更新"
                : "将建立一份新资料"
          }
          description={
            uploadMode === "update" ? (
              "将创建新的待检查版本；现有启用版本保持不变，直到你检查并启用新版。"
            ) : existing ? (
              <span>
                当前不会自动归组。
                <Button
                  type="link"
                  size="small"
                  onClick={() => {
                    changeUploadMode("update");
                    chooseUploadTarget(existing.source_id);
                  }}
                >
                  改为更新这份资料
                </Button>
                无关文献请使用不同文件名。
              </span>
            ) : (
              "新增资料与更新已有资料分别操作。上传后先检查正文，再决定是否启用。"
            )
          }
        />
      )}
      <p className="small-note">
        扫描件需先OCR。原文中的表格、公式和图片需要对照核对。
      </p>
      <Form
        form={uploadForm}
        layout="vertical"
        initialValues={{
          access_status: "unconfirmed",
        }}
      >
        <Form.Item name="title" label="资料名称">
          <Input placeholder="可留空，使用原文件名" maxLength={240} />
        </Form.Item>
        <div className="form-two">
          <Form.Item
            name="domain"
            label="专业方向"
            rules={[{ required: true, message: "请选择这份资料的专业方向" }]}
          >
            <Select
              placeholder="请选择专业方向"
              options={domains.map((d) => ({ value: d.key, label: d.label }))}
            />
          </Form.Item>
          <Form.Item
            name="language"
            label="正文语言"
            rules={[{ required: true, message: "请选择原文语言" }]}
          >
            <Select
              placeholder="请选择正文语言"
              options={[
                { value: "zh", label: "中文" },
                { value: "en", label: "English" },
                { value: "bilingual", label: "中英双语" },
              ]}
            />
          </Form.Item>
        </div>
        <div className="form-two">
          <Form.Item
            name="material_type"
            label="资料类型"
            rules={[{ required: true, message: "请选择资料类型" }]}
          >
            <Select
              placeholder="请选择资料类型"
              options={Object.entries(typeNames).map(([value, label]) => ({
                value,
                label,
              }))}
            />
          </Form.Item>
          <Form.Item
            name="version"
            label="版本标识 / 公开号"
            extra="专利填公开号；论文可填发表年份，或用“本次整理1”等自定义标识区分处理记录。"
            rules={[{ required: true, message: "请填写便于识别的版本标识" }]}
          >
            <Input placeholder="例如：CN107544337B 或 2025版" maxLength={120} />
          </Form.Item>
        </div>
        <Form.Item name="source_url" label="原始来源链接">
          <Input
            placeholder="期刊、Google Patents或原始发布页面"
            maxLength={2000}
          />
        </Form.Item>
        <Form.Item name="access_status" label="资料获取范围">
          <Select
            options={[
              { value: "publicly_available", label: "公开可获取" },
              { value: "authorized", label: "已获准使用" },
              { value: "unconfirmed", label: "使用范围待核对" },
            ]}
          />
        </Form.Item>
        <Collapse
          className="import-optional"
          ghost
          items={[
            {
              key: "additional",
              label: "补充作者、设备和适用条件（选填）",
              children: (
                <>
                  <p className="small-note">
                    未知信息可留空，后续核对时再补充。
                  </p>
                  <Form.Item name="publisher" label="发布单位 / 作者">
                    <Input placeholder="按原件登记" maxLength={200} />
                  </Form.Item>
                  <div className="form-two">
                    <Form.Item name="equipment" label="原文适用设备">
                      <Input placeholder="未知可留空" />
                    </Form.Item>
                    <Form.Item name="condition" label="原文适用工况">
                      <Input placeholder="未知可留空" />
                    </Form.Item>
                  </div>
                  <Form.Item name="scope" label="适用范围与限制">
                    <TextArea
                      rows={2}
                      maxLength={1200}
                      placeholder="保留原文条件；公开研究不自动作为本项目定值或规程。"
                    />
                  </Form.Item>
                  <Form.Item name="usage_note" label="使用与授权说明">
                    <TextArea
                      rows={2}
                      maxLength={600}
                      placeholder="出版著作及其他全文请登记允许使用的范围。"
                    />
                  </Form.Item>
                </>
              ),
            },
          ]}
        />
      </Form>
      <div className="upload-policy">
        <Icon name="shield" size={18} />
        <span>
          仅上传公开可获取或已获准使用的原文。资料接收不等于适用性审定或验收合格。
        </span>
      </div>
    </Drawer>
  );
}
