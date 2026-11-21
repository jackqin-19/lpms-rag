"""Prepare one new source locally; no database, inference or publication."""
import argparse
import json
import logging
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag_system.documents.parser import parse_document
from rag_system.documents.chunker import split_document
from rag_system.documents.source_checks import SourceIndex
from rag_system.services.resource_export import digest, json_bytes


def prepare(path, metadata, output):
    path, output = Path(path).resolve(), Path(output).resolve()
    if output.exists(): raise ValueError('输出目录已存在；请指定新目录')
    required = ('title','version','domain','language','usage_note')
    if any(not str(metadata.get(key,'')).strip() for key in required): raise ValueError('请提供title、version、domain、language、usage_note')
    allowed = set(required) | {'equipment','condition','publisher','source_url','access_status','material_type','source_kind','scope','date'}
    if set(metadata)-allowed: raise ValueError('资料登记含不支持字段；不要传模型配置、密钥或业务信号')
    raw = path.read_bytes()
    class Warnings(logging.Handler):
        count = 0
        def emit(self, record):
            if record.levelno >= logging.WARNING: self.count += 1
    collector = Warnings(); logger = logging.getLogger('pypdf'); logger.addHandler(collector)
    try:
        parsed = parse_document(path.name, raw)
        chunks = split_document(parsed, metadata['title'])
        index = SourceIndex(path); checks = [index.check(row['content'], row['metadata']) for row in chunks]
    finally:
        logger.removeHandler(collector)
    if collector.count:
        parsed.warnings.append('PDF文字层解析出现字体/编码等警告；文字相符不证明公式、符号或阅读顺序无误，需核对原件。')
    sha = digest(raw); source_id = digest((path.name+metadata['version']).encode())[:20]; revision = 'prepared-'+sha[:24]
    doc = {'id': revision, 'source_id': source_id, 'filename': path.name, 'title': metadata['title'],
        'version': metadata['version'], 'sha256': sha, 'original_suffix': path.suffix.lower(),
        'equipment': metadata.get('equipment','*'), 'condition': metadata.get('condition','*'),
        'metadata': {**metadata, 'applicability_status': 'unknown'}, 'status': 'prepared_candidate',
        'qualified': False, 'parser': parsed.parser, 'warnings': parsed.warnings}
    units = [{'id': revision+'-'+str(i), 'revision_id': revision, 'sequence': i, **row} for i,row in enumerate(chunks)]
    output.mkdir(parents=True, exist_ok=False)
    originals = output/'originals'; originals.mkdir()
    shutil.copyfile(path, originals/(sha+path.suffix.lower()))
    (output/'prepared_snapshot.json').write_bytes(json_bytes({'schema':'resource-snapshot.v1','documents':[doc],'units':units}))
    report = {'original_sha256': sha, 'parser': parsed.parser, 'source_sections': len(parsed.sections),
        'units': len(units), 'text_matched': sum(row['status']=='matched' for row in checks), 'warnings': parsed.warnings,
        'source_checks': checks, 'database_modified': False, 'published': False, 'professional_acceptance': False}
    report['extraction_warning_count'] = collector.count
    (output/'processing_report.json').write_bytes(json_bytes(report))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = prepare(args.input, json.loads(args.metadata.read_text(encoding='utf-8')), args.output)
    print(json.dumps({key:value for key,value in report.items() if key!='source_checks'}, ensure_ascii=False, indent=2))
