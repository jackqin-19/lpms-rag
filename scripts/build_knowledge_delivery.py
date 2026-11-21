"""Explicit read-only knowledge export, followed by local integrity verification."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rag_system.services.resource_export import load_published_snapshot, write_resource_package, seal_package, verify_package, json_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--published', action='store_true', help='读取当前PostgreSQL发布库，不作任何写入')
    source.add_argument('--snapshot', type=Path, help='离线读取快照；不连接数据库或模型')
    parser.add_argument('--originals-root', type=Path, default=ROOT/'data/originals')
    parser.add_argument('--reviews', type=Path, help='仅文字对照及排除记录，不能代替专业签收')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--check-rendering', action='store_true', help='用本地Poppler逐页对比原件与导出附件，不涉及工程审定')
    args = parser.parse_args()
    snapshot = load_published_snapshot() if args.published else json.loads(args.snapshot.read_text(encoding='utf-8'))
    reviews = json.loads(args.reviews.read_text(encoding='utf-8')) if args.reviews else {}
    summary = write_resource_package(snapshot, args.originals_root, args.output, reviews)
    tools = args.output/'tools'
    files = ['scripts/build_knowledge_delivery.py', 'scripts/prepare_knowledge_source.py', 'scripts/verify_knowledge_delivery.py',
             'rag_system/__init__.py', 'rag_system/services/__init__.py', 'rag_system/services/resource_export.py',
             'rag_system/documents/__init__.py', 'rag_system/documents/source_checks.py',
             'rag_system/documents/page_fidelity.py',
             'rag_system/documents/resource_context.py',
             'rag_system/documents/parser.py', 'rag_system/documents/chunker.py', 'rag_system/documents/paragraphs.py']
    for name in files:
        target = tools/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT/name, target)
    versions = {name: importlib.metadata.version(name) for name in ('pypdf','python-docx','fonttools')}
    (tools/'requirements.txt').write_text('\n'.join(f'{name}=={version}' for name,version in versions.items())+'\n', encoding='utf-8')
    (tools/'README.md').write_text('''# 可复用处理与校验程序

需要Python 3.11或以上及requirements.txt中的依赖。本包不含解释器、安装轮包、模型、数据库或密钥。
以下命令从本资源包根目录执行；离线模式不加载Django、模型或原运行数据库。

```text
python -B tools/scripts/verify_knowledge_delivery.py .
python -B tools/scripts/build_knowledge_delivery.py --snapshot provenance/input_snapshot.json --originals-root originals --reviews provenance/text_reviews.json --output ../rebuilt-new-version
python -B tools/scripts/prepare_knowledge_source.py --input /path/to/new-document.pdf --metadata /path/to/source.json --output ../new-source-preview
```

prepare读取新文件并形成处理快照与检查报告，不导入、不发布、不改原件。扫描件拒绝伪装成成功，复杂表格与图文需人工整理。
元数据至少提供title、version、domain、language、usage_note；未知设备/工况保持未知，不自行填适用结论。
生成包和填写的核对表不能自动变成合格或签收状态。冻结包修改后必须形成新版本。
''', encoding='utf-8')
    if args.check_rendering:
        from rag_system.documents.page_fidelity import audit_page_renders
        rendering = audit_page_renders(args.output, args.output/'review/page_renders')
        if not rendering['passed']: raise ValueError('导出附件与原页渲染不一致；没有冻结为交付包')
        summary['source_pages_render_checked'] = rendering['pages_checked']
        (args.output/'metadata/summary.json').write_bytes(json_bytes(summary))
    seal_package(args.output, {'processor_versions': versions, 'summary': summary,
                              'database_modified': False, 'models_called': False})
    print(json.dumps({'summary': summary, 'verification': verify_package(args.output)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
