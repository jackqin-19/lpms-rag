"""Import the verified public-reference bundle; keep demo documents archived."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from rag import Rag


def main():
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'));rag=Rag(cfg)
    registry=json.loads((ROOT/'knowledge_sources/registry.json').read_text(encoding='utf-8'))
    results=[]
    for source in registry:
        if source.get('collection')!='首批公开通用参考':continue
        units=[json.loads(line) for line in (ROOT/'knowledge_sources/units'/(source['id']+'.jsonl')).read_text(encoding='utf-8').splitlines() if line]
        result=rag.ingest_prepared(source,units,(ROOT/source['original_path']).read_bytes())
        results.append({'source_id':source['id'],**result});print(results[-1],flush=True)
    # Retain initial examples and their originals; exclude them from engineering retrieval.
    with rag.db() as db:
        db.execute("UPDATE documents SET published=0,metadata=? WHERE version LIKE 'DEMO-%' AND filename LIKE '%示例%'",
                   (json.dumps({'collection':'流程示例（归档，不计正文）','scope':'示例文本，不是核电工程依据'},ensure_ascii=False),))
    (ROOT/'knowledge_sources/reports/import.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rag.status(),ensure_ascii=False),flush=True)
    # CPU BGE only; sequential batches fit the 8GB VRAM deployment arrangement.
    print('Encoding pending units with BGE-M3 on CPU...',flush=True)
    result=rag.reindex();print(json.dumps(result,ensure_ascii=False),flush=True)
    (ROOT/'knowledge_sources/reports/index.json').write_text(json.dumps({**result,'status':rag.status()},ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
