"""Independently recount the shipped units and verify files, pages and index."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'knowledge_sources'
HAN=re.compile(r'[\u4e00-\u9fff]')
def norm(t):return re.sub(r'\s+','',t)


def main():
    registry=json.loads((BASE/'registry.json').read_text(encoding='utf-8'))
    if not (BASE/'knowledge_units.jsonl').exists():
        database=ROOT/'data/knowledge.db';documents=chunks=0
        if database.exists():
            with sqlite3.connect(database) as db:
                documents=db.execute('SELECT count(*) FROM documents').fetchone()[0]
                chunks=db.execute('SELECT count(*) FROM chunks').fetchone()[0]
        if documents or chunks:raise ValueError('知识库非空，但缺少本批知识片段清单；需要重新建立出处核验依据。')
        for source in registry:
            if hashlib.sha256((ROOT/source['original_path']).read_bytes()).hexdigest()!=source['sha256']:raise ValueError('保留源资料哈希不匹配')
        result={'passed':True,'library_empty':True,'documents':0,'active_chunks':0,'indexed_chunks':0,'deduplicated_body_han_chars':0,
                'retained_source_pdf_files':len(registry),'scope':'本地知识库已清空；保留的源资料仅供重新筛选，不计入当前知识库。'}
        (BASE/'reports/integrity_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    units=[json.loads(x) for x in (BASE/'knowledge_units.jsonl').read_text(encoding='utf-8').splitlines()]
    seen=set();sentence_seen=set();chars=0;counts=Counter();spans=0
    pages={s['id']:json.loads((BASE/'extracted'/(s['id']+'_pages.json')).read_text(encoding='utf-8')) for s in registry if s.get('collection')=='首批公开通用参考'}
    for s in registry:
        if hashlib.sha256((ROOT/s['original_path']).read_bytes()).hexdigest()!=s['sha256']:raise ValueError('Original hash mismatch '+s['id'])
    for u in units:
        key=norm(u['content']);h=hashlib.sha256(key.encode()).hexdigest()
        if h in seen:raise ValueError('Duplicate knowledge unit')
        seen.add(h)
        original=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]','',pages[u['source_id']][u['pdf_page']-1]['text'])
        if key not in norm(original):raise ValueError('Source span mismatch '+u['id'])
        spans+=1
        for sentence in re.split(r'[。！？；]',u['content']):
            key=norm(sentence);n=len(HAN.findall(key))
            if n>=12 and key not in sentence_seen:chars+=n;counts[u['source_id']]+=n;sentence_seen.add(key)
    expected=json.loads((BASE/'reports/body_count.json').read_text(encoding='utf-8'))
    if chars!=expected['body_han_chars'] or chars<100000:raise ValueError('Count discrepancy')
    with sqlite3.connect(ROOT/'data/knowledge.db') as db:
        active=db.execute('SELECT count(*),sum(vector IS NOT NULL) FROM chunks c JOIN documents d ON d.id=c.doc_id WHERE d.published=1').fetchone()
        accepted=sum(json.loads(r[0]).get('body_han_chars',0) for r in db.execute('SELECT metadata FROM documents WHERE published=1'))
        legacy=db.execute("SELECT count(*) FROM documents WHERE published=1 AND version LIKE 'DEMO-%'").fetchone()[0]
        if active[0]!=active[1] or accepted!=chars or legacy:raise ValueError('Index is incomplete or demo isolation failed')
    result={'passed':True,'raw_pdf_hashes_checked':len(registry),'units_verified_against_original_pages':spans,
            'deduplicated_body_han_chars':chars,'per_source':dict(counts),'active_chunks':active[0],'indexed_chunks':active[1],
            'active_demo_documents':legacy,'metadata_excluded':True,'raw_duplicates_and_reserve_excluded':True,
            'scope':'结构与计数核验；不是工程适用性批准或合同验收'}
    (BASE/'reports/integrity_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (BASE/'资料清单.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['编号','名称','版本','用途','本批分类','有效正文汉字（保守计数）','原件页数','官方发布页','原始PDF','SHA256'])
        for s in registry:w.writerow([s['id'],s['title'],s['code'],s['purpose'],s['collection'],s.get('body_han_chars',0),s['pages'],s['notice_url'],s['download_url'],s['sha256']])
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
