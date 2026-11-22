import React, { useState } from "react";
import { Alert, Input, Modal, Select } from "antd";
import { api } from "../lib/api";
import { categoryKeys } from "../lib/catalog";

export default function CategoryDialog({ document, domains, onCancel, onSaved }) {
  const [original] = useState(() => document ? categoryKeys(document.metadata) : []);
  const [tags, setTags] = useState(original);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const save = async () => {
    if (saving) return;
    setSaving(true);
    try {
      if (document) await api("document/" + document.id + "/categories", { domains: tags, previous: original });
      else await api("categories", { label: name.trim() });
      await onSaved();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal title={document ? "修改文献分类" : "新增分类"} open onCancel={() => !saving && onCancel()}
      onOk={save} confirmLoading={saving} okText={document ? "保存" : "新增"}
      okButtonProps={{ disabled: !document && !name.trim() }} cancelText="取消">
      {document ? <>
        <p>{document.title} · {document.version}</p>
        <Select mode="multiple" allowClear aria-label="文献分类" placeholder="待分类"
          style={{ width: "100%" }} value={tags} optionFilterProp="label" onChange={setTags}
          options={domains.map((d) => ({ value: d.key, label: d.label }))} />
        <p className="muted">可多选或留空。保存后，此版本按新的分类参与筛选。</p>
      </> : <Input aria-label="分类名称" placeholder="例如：一回路管道" maxLength={60}
        autoFocus value={name} onChange={(e) => setName(e.target.value)} />}
      {error && <Alert type="error" showIcon title={error} />}
    </Modal>
  );
}
