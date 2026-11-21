"""Verify a frozen resource package without importing or publishing knowledge."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag_system.services.resource_export import assemble_resources, verify_package

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--recheck-originals', action='store_true', help='重新逐条匹配原件文字；不是专业审定')
    args = parser.parse_args()
    report = verify_package(args.package)
    if args.recheck_originals:
        snapshot = json.loads((args.package/'provenance/input_snapshot.json').read_text(encoding='utf-8'))
        reviews = json.loads((args.package/'provenance/text_reviews.json').read_text(encoding='utf-8'))
        resources, _, _ = assemble_resources(snapshot, args.package/'originals', reviews)
        original = [json.loads(line) for line in (args.package/'metadata/units.jsonl').read_text(encoding='utf-8').splitlines()]
        expected = {row['unit_id']:row for row in original}
        if {row['unit_id'] for row in resources} != set(expected): raise ValueError('重处理单元集合不一致')
        for row in resources:
            if (row['content_sha256'] != expected[row['unit_id']]['content_sha256'] or
                    row['source_text_check'] != expected[row['unit_id']]['source_text_check']):
                raise ValueError('重处理文字检查与冻结记录不一致：'+row['unit_id'])
        report['source_text_rechecked'] = len(resources)
    print(json.dumps(report, ensure_ascii=False, indent=2))
