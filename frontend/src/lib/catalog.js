export const domains = [
  { key: "loose_parts", label: "松脱部件", en: "LOOSE PARTS", icon: "pulse" },
  {
    key: "rotating",
    label: "主泵与旋转机械",
    en: "ROTATING MACHINERY",
    icon: "rotate",
  },
  { key: "valves", label: "关键阀门", en: "CRITICAL VALVES", icon: "valve" },
  {
    key: "other_primary",
    label: "其他关键设备",
    en: "PRIMARY EQUIPMENT",
    icon: "grid",
  },
];
export function categoryKeys(metadata) {
  return metadata.domains ?? (metadata.domain && metadata.domain !== "unassigned" ? [metadata.domain] : []);
}
export function matchesCategory(metadata, key) {
  const tags = categoryKeys(metadata);
  return !key || (key === "unassigned" ? !tags.length : tags.includes(key));
}
export function categoryLabel(metadata, catalog) {
  return categoryKeys(metadata).map((key) => catalog.find((item) => item.key === key)?.label || key).join("、") || "待分类";
}
export const stateNames = {
  draft: "待检查",
  published: "已启用",
  superseded: "历史版本",
  withdrawn: "已停用",
};
export const taskNames = {
  queued: "排队中",
  running: "处理中",
  completed: "已完成",
  failed: "处理失败",
};
export const typeNames = {
  literature: "学术文献",
  patent: "专利说明书",
  design_report: "设计文件 / 报告",
  book: "出版著作",
  standard: "标准规范",
  manual: "技术手册",
  case_report: "案例报告",
  reference: "其他参考",
};
export const langNames = {
  zh: "中文",
  en: "English",
  bilingual: "中英双语",
  unknown: "待登记",
};
export const date = (value) =>
  value
    ? new Date(value).toLocaleString("zh-CN", {
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
