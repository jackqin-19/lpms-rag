'use strict';

const $ = id => document.getElementById(id);
const stateNames = {draft: '待核对', published: '可检索', superseded: '已替代', withdrawn: '已撤回'};
const kindNames = {reference: '通用参考', project_document: '本项目资料', standard: '标准规范', research: '研究文献 / 专利', case_report: '完整案例', public_notice: '事件通报', example: '流程示例'};
let selectedDoc = null;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

async function api(path, data) {
  const response = await fetch('/api/' + path, data === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(result.detail)
      ? result.detail.map(item => `${item.loc.join('.')}: ${item.msg}`).join('\n')
      : result.detail || '请求失败';
    throw Error(detail);
  }
  return result;
}

function message(id, text, error = false) {
  $(id).textContent = text;
  $(id).className = 'message' + (error ? ' error' : '');
}

function sourceLink(url, label) {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  const link = el('a', label, 'official-link');
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

async function refresh() {
  const status = await api('status');
  $('status').textContent = `${status.llm_model} · ${status.embedding_model} / ${status.embedding_device}\n` +
    `${status.published} 份可检索资料 · ${status.pending_review} 个版本待核对\n` +
    `正文去重统计 ${status.body_han_chars.toLocaleString()} 汉字\n` +
    `已登记合格正文 ${status.qualified_body_han_chars.toLocaleString()} 汉字（待验收）`;
  $('status').style.whiteSpace = 'pre-line';
  const box = $('collectionSummary');
  box.replaceChildren();
  if (!status.published) {
    const note = el('div', undefined, 'batch-note');
    note.append(el('b', '当前没有可检索资料'), el('p', '请导入、核对并发布资料。不会自动导入历史语料。', 'hint'));
    box.append(note);
  }
  await renderDocuments();
}

async function renderDocuments() {
  const documents = await api('documents');
  const visible = documents.filter(doc => $('showHistory').checked || ['draft', 'published'].includes(doc.status));
  $('documents').replaceChildren();
  if (!visible.length) $('documents').append(el('p', '尚无资料，请先导入经过筛选的专业资料。', 'hint'));
  for (const doc of visible) {
    const card = el('div', undefined, 'doc');
    card.append(el('h3', doc.title), el('span', stateNames[doc.status], 'pill' + (doc.published ? '' : ' pending')),
      el('p', `${doc.version} · ${doc.chunks} 个单元 · ${doc.embedded} 已编码`, 'hint'),
      el('p', kindNames[doc.metadata.source_kind] || '待核对资料', 'hint'));
    if (doc.warnings.length) card.append(el('p', `${doc.warnings.length} 条解析提示需要核对`, 'hint'));
    const button = el('button', '查看正文、版本与原件', 'secondary');
    button.onclick = () => showSource(doc.id).catch(error => message('indexMessage', error.message, true));
    card.append(button);
    $('documents').append(card);
  }
}

async function showSource(id) {
  const doc = await api('document/' + encodeURIComponent(id));
  selectedDoc = doc;
  $('sourceTitle').textContent = doc.title;
  $('sourceMeta').textContent = `${doc.version} · ${stateNames[doc.status]} · ${kindNames[doc.metadata.source_kind] || '待核对资料'}\n` +
    `设备：${doc.equipment === '*' ? '未知' : doc.equipment} · 工况：${doc.condition === '*' ? '未知' : doc.condition}\n` +
    `${doc.metadata.scope || '请对照原件确认适用范围。'}\nSHA-256 ${doc.sha256}`;
  $('sourceMeta').style.whiteSpace = 'pre-line';
  $('sourceBody').textContent = doc.body;
  $('sourceWarnings').replaceChildren(...doc.warnings.map(warning => el('div', warning, 'warning')));
  $('reviewWarnings').checked = false;
  $('qualified').checked = !!doc.qualified;
  $('reviewNote').value = '';
  $('withdrawReason').value = '';
  $('publishButton').textContent = doc.published ? '保存核对与合格登记' : '核对并发布此版本';
  $('originalLink').href = '/api/original/' + encodeURIComponent(id);
  $('jsonLink').href = '/api/document/' + encodeURIComponent(id) + '/export';
  $('mdLink').href = '/api/document/' + encodeURIComponent(id) + '/export?format=md';
  message('sourceMessage', '发布此版本后，同一资料的旧版本将停止参与检索，历史原件仍保留。');
  if (!$('sourceDialog').open) $('sourceDialog').showModal();
}

document.querySelectorAll('.tab').forEach(button => button.onclick = () => {
  document.querySelectorAll('.tab').forEach(tab => tab.classList.toggle('active', tab === button));
  ['ask', 'library', 'connect'].forEach(id => $(id).classList.toggle('hidden', id !== button.dataset.tab));
});
document.querySelectorAll('.example').forEach(button => button.onclick = () => {
  $('question').value = button.textContent;
  $('question').focus();
});
$('showHistory').onchange = () => renderDocuments().catch(error => message('indexMessage', error.message, true));
$('closeDialog').onclick = () => $('sourceDialog').close();

$('publishButton').onclick = async () => {
  const button = $('publishButton');
  button.disabled = true;
  try {
    if (!$('reviewWarnings').checked) throw Error('请先对照原件核对正文、出处与解析提示，并勾选确认。');
    await api('publish', {document_id: selectedDoc.id, reviewed: true,
      acknowledge_warnings: $('reviewWarnings').checked,
      count_as_qualified: $('qualified').checked, review_note: $('reviewNote').value.trim()});
    message('sourceMessage', '核对记录已保存，此版本已发布。尚未编码时请更新向量索引。');
    await refresh();
  } catch (error) { message('sourceMessage', error.message, true); }
  finally { button.disabled = false; }
};

$('withdrawButton').onclick = async () => {
  const button = $('withdrawButton');
  button.disabled = true;
  try {
    const reason = $('withdrawReason').value.trim();
    if (!reason) throw Error('请填写撤回原因。');
    await api('withdraw', {document_id: selectedDoc.id, reason});
    message('sourceMessage', '已撤回，停止用于检索；历史原件和记录保留。');
    await refresh();
  } catch (error) { message('sourceMessage', error.message, true); }
  finally { button.disabled = false; }
};

$('indexButton').onclick = async () => {
  const button = $('indexButton');
  button.disabled = true;
  message('indexMessage', '正在编码已发布资料，首次加载模型可能稍慢…');
  try {
    const result = await api('reindex', {});
    message('indexMessage', `本次已编码 ${result.indexed} 个单元。`);
    await refresh();
  } catch (error) { message('indexMessage', error.message, true); }
  finally { button.disabled = false; }
};

$('upload').onsubmit = async event => {
  event.preventDefault();
  const file = $('file').files[0];
  if (!file) return;
  if (file.size > 20_000_000) { message('uploadMessage', '文件超过20MB', true); return; }
  const button = $('uploadButton');
  button.disabled = true;
  message('uploadMessage', '正在提取正文并建立待核对版本…');
  try {
    const content = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
    const result = await api('ingest', {filename: file.name, content_base64: content,
      title: $('docTitle').value, version: $('version').value,
      equipment: $('docEquipment').value, condition: $('docCondition').value,
      metadata: {source_kind: $('sourceKind').value, source_url: $('sourceUrl').value,
        publisher: $('publisher').value, scope: $('scope').value}});
    message('uploadMessage', result.unchanged ? '内容和元数据未变化，已定位到现有版本。' : `已建立待核对版本，共 ${result.chunks} 个知识单元。`);
    await refresh();
    await showSource(result.id);
  } catch (error) { message('uploadMessage', error.message, true); }
  finally { button.disabled = false; }
};

function renderResult(result) {
  $('result').replaceChildren();
  const meta = el('div', undefined, 'meta');
  meta.append(el('span', result.mode, 'pill'), el('span', `${result.stats.elapsed_seconds}s · ${result.model}`));
  $('result').append(meta, el('div', result.answer, 'answer'));
  // Older servers still return warnings only; keep them visible in that case.
  const notices = result.notices || result.warnings.map(message => ({message, display: 'warning'}));
  notices.filter(notice => notice.display === 'warning').forEach(notice =>
    $('result').append(el('div', notice.message, 'warning')));
  notices.filter(notice => notice.display === 'note').forEach(notice =>
    $('result').append(el('p', notice.message, 'result-note')));
  const reduced = notices.some(notice => notice.code === 'context_reduced');
  if (reduced) $('result').append(el('p', `本次回答使用 ${result.stats.generation_evidence_count} / ${result.stats.retrieved_evidence_count} 份检索证据；缩减原因见详情。`, 'result-note'));
  if (result.evidence.length) $('result').append(el('h2', '原文证据与出处'));
  for (const evidence of result.evidence) {
    const node = el('div', undefined, 'evidence');
    node.append(el('h3', `[${evidence.citation}] ${evidence.title}`),
      el('div', `${evidence.version} · ${evidence.location}`, 'source'),
      el('div', evidence.content, 'quote'),
      el('div', `${kindNames[evidence.source_metadata.source_kind] || '参考资料'} · 文件指纹 ${evidence.sha256.slice(0, 12)}…`, 'source'));
    const button = el('button', '查看此版本正文与原件', 'secondary');
    button.onclick = () => showSource(evidence.doc_id).catch(error => message('askMessage', error.message, true));
    node.append(button);
    const link = sourceLink(evidence.source_metadata.source_url || evidence.source_metadata.notice_url || evidence.source_metadata.download_url, '原始发布页面');
    if (link) node.append(link);
    $('result').append(node);
  }
  const details = el('details', undefined, 'retrieval-details');
  details.append(el('summary', '检索与核对详情'));
  if (result.warnings.length) {
    const list = el('ul');
    result.warnings.forEach(warning => list.append(el('li', warning)));
    details.append(list);
  }
  details.append(el('p', '引用编号检查不代表逐条结论已获原文支持。', 'hint'),
    el('h3', '本次检索使用的背景信息'),
    el('pre', JSON.stringify(result.retrieval_context, null, 2), 'code integration-example'));
  $('result').append(details);
}

$('askButton').onclick = async () => {
  const question = $('question').value.trim();
  if (!question) { message('askMessage', '请先填写问题。', true); return; }
  let facts;
  try {
    facts = $('facts').value.trim() ? JSON.parse($('facts').value) : {};
    if (!facts || Array.isArray(facts) || typeof facts !== 'object') throw Error();
  } catch { message('askMessage', '信号分析结果必须是有效的JSON对象。', true); return; }
  const button = $('askButton');
  button.disabled = true;
  message('askMessage', $('generate').checked ? '正在检索并调用本地模型…' : '正在检索原文证据…');
  try {
    const result = await api('ask', {question,
      known_conditions: {equipment: $('equipment').value, condition: $('condition').value},
      business_context: {file_id: $('fileId').value, channel_id: $('channelId').value, measurement_point: $('point').value},
      signal_facts: facts, generate: $('generate').checked});
    renderResult(result);
    message('askMessage', '完成。请核对原文及其适用范围。');
  } catch (error) { message('askMessage', error.message, true); }
  finally { button.disabled = false; }
};

refresh().catch(error => { $('status').textContent = '本地服务连接失败：' + error.message; });
