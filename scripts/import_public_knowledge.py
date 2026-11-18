"""Historical collection tool. Imports drafts only; never automatically publishes."""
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
    (ROOT/'knowledge_sources/reports/import.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(rag.status(),ensure_ascii=False),flush=True)
    print('Imported as drafts only. Review and publish explicitly in the local interface before indexing.',flush=True)


if __name__=='__main__':main()
