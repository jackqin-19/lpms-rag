"""Prepare or recount an external review sheet for one frozen resource package."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag_system.services.resource_export import count_ledger, verify_package

DECISION_FIELDS = ['原文准确', '独立语义完整', '适用范围已核对', '范围及依据', '审校人', '决定']


def load_candidates(package):
    verify_package(package)
    def records(name):
        return [json.loads(line) for line in (package/name).read_text(encoding='utf-8').splitlines()]
    bodies = {row['unit_id']: row['content'] for row in records('body/units.jsonl')}
    return [{**row, 'content': bodies[row['unit_id']]} for row in records('metadata/units.jsonl')
            if row['count_eligibility'] == 'candidate']


def template(package, candidates):
    snapshot = hashlib.sha256((package/'manifest.json').read_bytes()).hexdigest()
    originals = {row['id']: row['original_relative_path'] for row in
                 json.loads((package/'metadata/sources.json').read_text(encoding='utf-8'))}
    for unit in candidates:
        locator = unit['source_locator']
        row = {'快照': snapshot, '条目标识': unit['unit_id'], '版本': unit['source_revision_id'],
               '正文指纹': unit['content_sha256'], '文献': unit['source_code'],
               '包内原件': originals[unit['source_revision_id']], '位置': ' / '.join(locator['locations']),
               '候选正文': unit['content'], '需合读条目': ' '.join(unit['required_context']),
               **dict.fromkeys(DECISION_FIELDS, ''), '决定': '待审'}
        yield {key: "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) else value
               for key, value in row.items()}


def summarize(sheet, expected, candidates):
    by_id = {row['条目标识']: row for row in expected}
    seen, approved = set(), set()
    counts = dict.fromkeys(('待审', '退回', '通过'), 0)
    for row in sheet:
        uid = row['条目标识']
        if uid not in by_id or uid in seen:
            raise ValueError(f'未知或重复条目 {uid}')
        seen.add(uid)
        if any(row.get(key) != value for key, value in by_id[uid].items() if key not in DECISION_FIELDS):
            raise ValueError(f'冻结来源或正文与表格不符 {uid}')
        decision = row['决定']
        if decision not in counts:
            raise ValueError(f'无法识别的决定 {uid}')
        if decision != '待审' and not all(row[key].strip() for key in ('范围及依据', '审校人')):
            raise ValueError(f'须登记审校人和范围及依据 {uid}')
        if decision == '通过':
            if any(row[key] != '是' for key in DECISION_FIELDS[:3]):
                raise ValueError(f'三项核对尚未全部确认 {uid}')
            approved.add(uid)
        counts[decision] += 1
    if len(seen) != len(by_id):
        raise ValueError('条目缺失，请保留全表并将未完成行标为待审')
    ledger = count_ledger([unit for unit in candidates if unit['unit_id'] in approved])
    return {**counts, '表内通过正文去重汉字': sum(row['unique_candidate_han'] for row in ledger),
            '口径': '从表中通过的原文重新去重。签署人身份、专业结论及合同验收由项目方确认。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--create', type=Path)
    mode.add_argument('--count', type=Path)
    args = parser.parse_args()
    candidates = load_candidates(args.package)
    rows = list(template(args.package, candidates))
    if args.create:
        if not rows or args.create.resolve().is_relative_to(args.package.resolve()):
            parser.error('需要含中文候选条目的资源包，输出请选择包外新文件')
        with args.create.open('x', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    else:
        with args.count.open(encoding='utf-8-sig', newline='') as stream:
            print(json.dumps(summarize(csv.DictReader(stream), rows, candidates), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
