import base64
import collections
from contextlib import contextmanager
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import threading
import time
from model_client import ModelClient

ROOT = Path(__file__).resolve().parent
STOP = {'什么','哪些','如何','怎么','是否','可以','需要','这个','我们','一个','哪里','为什么'}


def tokens(text):
    output=[]
    for term in re.findall(r'[a-z0-9_-]+|[\u4e00-\u9fff]+',text.lower()):
        if re.fullmatch(r'[\u4e00-\u9fff]+',term):
            output.extend(term[i:i+2] for i in range(len(term)-1) if term[i:i+2] not in STOP)
        else:
            output.append(term)
    return output


def cosine(a,b):
    if len(a)!=len(b) or not a or not all(math.isfinite(x) for x in a+b):
        raise ValueError('向量维度或数值不匹配，请重建索引')
    norm=math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b))/norm if norm else 0.0


def extract(filename, raw):
    suffix=Path(filename).suffix.lower()
    if suffix in ('.txt','.md'):
        return [('文本',raw.decode('utf-8-sig'))]
    if suffix=='.pdf':
        from pypdf import PdfReader
        pages=[(f'第{i+1}页',p.extract_text() or '') for i,p in enumerate(PdfReader(io.BytesIO(raw)).pages)]
        if not any(t.strip() for _,t in pages):
            raise ValueError('PDF没有可提取文字，扫描版请先OCR后导入。此Demo不伪造识别结果。')
        return pages
    if suffix=='.docx':
        from docx import Document
        doc=Document(io.BytesIO(raw))
        # Paragraphs only: do not pretend that complex tables/figures have been parsed.
        return [('Word正文（不含图表）','\n'.join(p.text for p in doc.paragraphs))]
    raise ValueError('支持UTF-8 TXT、Markdown、文字版PDF和Word正文')


def split_units(sections, title):
    result=[]
    for label,text in sections:
        pending=[]; heading=title; start=1
        def flush():
            nonlocal pending
            if pending:
                result.append({'content':'\n'.join(t for _,t in pending),'heading':heading,
                               'location':f'{label} · 行{pending[0][0]}–{pending[-1][0]}'})
                pending=[]
        for num,line in enumerate(text.splitlines(),1):
            if line.startswith('#'):
                flush();heading=line.lstrip('# ').strip()
            elif not line.strip():
                flush()
            else:
                if pending and sum(len(t) for _,t in pending)+len(line)>420:
                    flush()
                # A long PDF line is segmented without changing its line locator.
                for j in range(0,len(line),420):
                    if j:flush()
                    pending.append((num,line[j:j+420]))
        flush()
    if not result:raise ValueError('没有提取到正文')
    if len(result)>3000:raise ValueError('Demo单文件最多3000个片段，请拆分资料')
    return result


class Rag:
    def __init__(self, config, database=None, client=None):
        self.config=config; self.client=client or ModelClient(config)
        self.database=str(database or ROOT/'data/knowledge.db')
        Path(self.database).parent.mkdir(parents=True,exist_ok=True)
        self.model_lock=threading.Lock()
        with self.db() as db:
            db.executescript('''
              CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY,filename TEXT UNIQUE,title TEXT,version TEXT,
                equipment TEXT,condition TEXT,published INTEGER,body TEXT,sha256 TEXT,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
              CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY,doc_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
                heading TEXT,location TEXT,content TEXT,vector TEXT,embed_model TEXT);
            ''')
            for table in ('documents','chunks'):
                if 'metadata' not in {r['name'] for r in db.execute(f'PRAGMA table_info({table})')}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN metadata TEXT NOT NULL DEFAULT '{{}}'")

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.database,timeout=20);db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:yield db
        finally:db.close()

    def ingest(self,filename,raw,title='',version='',equipment='*',condition='*',published=False):
        filename=Path(filename.replace('\\','/')).name
        if len(raw)>20_000_000:raise ValueError('单文件上限20MB')
        if not version.strip():raise ValueError('请填写资料版本')
        title=title.strip() or filename
        sections=extract(filename,raw);chunks=split_units(sections,title)
        digest=hashlib.sha256(raw).hexdigest();doc_id=hashlib.sha256(filename.encode()).hexdigest()[:16]
        with self.db() as db:
            old=db.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
            if old and all(old[k]==v for k,v in {'sha256':digest,'title':title,'version':version,'equipment':equipment,'condition':condition}.items()):
                return {'id':doc_id,'unchanged':True,'chunks':len(chunks)}
            db.execute('INSERT INTO documents(id,filename,title,version,equipment,condition,published,body,sha256) VALUES(?,?,?,?,?,?,?,?,?) '
                       'ON CONFLICT(id) DO UPDATE SET title=excluded.title,version=excluded.version,equipment=excluded.equipment,'
                       "condition=excluded.condition,published=excluded.published,body=excluded.body,sha256=excluded.sha256,metadata='{}',updated_at=CURRENT_TIMESTAMP",
                       (doc_id,filename,title,version,equipment or '*',condition or '*',int(published),'\n\n'.join(f'【{label}】\n{text}' for label,text in sections),digest))
            db.execute('DELETE FROM chunks WHERE doc_id=?',(doc_id,))
            for i,c in enumerate(chunks):
                db.execute('INSERT INTO chunks(id,doc_id,heading,location,content,vector,embed_model) VALUES(?,?,?,?,?,NULL,NULL)',(f'{doc_id}-{digest[:8]}-{i}',doc_id,c['heading'],c['location'],c['content']))
        # Store raw files by a content hash, never by user-supplied filesystem path.
        dest=Path(self.database).parent/'originals';dest.mkdir(exist_ok=True)
        (dest/(digest+Path(filename).suffix.lower())).write_bytes(raw)
        return {'id':doc_id,'unchanged':False,'chunks':len(chunks)}

    def ingest_prepared(self,source,units,raw):
        """Import source-span-verified units while preserving original PDF locators."""
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('原件哈希不匹配')
        if not units or any(u['source_id']!=source['id'] for u in units):raise ValueError('知识单元来源不匹配')
        filename=Path(source['original_path']).name
        did=hashlib.sha256(filename.encode()).hexdigest()[:16]
        metadata={k:source[k] for k in ('id','code','date','notice_url','download_url','category','purpose','scope','publisher','version_status','state','collection','body_han_chars','sha256') if k in source}
        metadata['review_state']='原文跨度自动校验与图文抽查；允许本地检索，待项目专业适用性审定'
        md=json.dumps(metadata,ensure_ascii=False,sort_keys=True)
        with self.db() as db:
            old=db.execute('SELECT sha256,metadata FROM documents WHERE id=?',(did,)).fetchone()
            count=db.execute('SELECT count(*) FROM chunks WHERE doc_id=?',(did,)).fetchone()[0]
            if old and old['sha256']==source['sha256'] and old['metadata']==md and count==len(units):
                return {'id':did,'unchanged':True,'chunks':count}
            body='\n\n'.join(f'【{u.get("location") or ("PDF第"+str(u["pdf_page"])+"页")} · 条款{u["clause"]} · {u["heading"]}】\n{u["content"]}' for u in units)
            db.execute('INSERT INTO documents(id,filename,title,version,equipment,condition,published,body,sha256,metadata) VALUES(?,?,?,?,?,?,?,?,?,?) '
                       'ON CONFLICT(id) DO UPDATE SET title=excluded.title,version=excluded.version,equipment=excluded.equipment,condition=excluded.condition,'
                       'published=excluded.published,body=excluded.body,sha256=excluded.sha256,metadata=excluded.metadata,updated_at=CURRENT_TIMESTAMP',
                       (did,filename,source['title'],source['code'],'*','*',1,body,source['sha256'],md))
            db.execute('DELETE FROM chunks WHERE doc_id=?',(did,))
            for u in units:
                um={k:u[k] for k in ('id','clause','chapter','heading','pdf_page','printed_page','entity_type','review_state','relations','content_sha256') if k in u}
                printed=f'（印刷第{u["printed_page"]}页）' if u.get('printed_page') else ''
                location=u.get('location') or f'PDF第{u["pdf_page"]}页{printed} · 条款{u["clause"] or "正文"}'
                heading=f'{source["title"]} · {u["heading"]} · {u["clause"]}'
                db.execute('INSERT INTO chunks(id,doc_id,heading,location,content,metadata) VALUES(?,?,?,?,?,?)',
                           (u['id'],did,heading,location,u['content'],json.dumps(um,ensure_ascii=False)))
        dest=Path(self.database).parent/'originals';dest.mkdir(exist_ok=True)
        (dest/(source['sha256']+Path(filename).suffix)).write_bytes(raw)
        return {'id':did,'unchanged':False,'chunks':len(units)}

    def documents(self):
        with self.db() as db:
            result=[dict(r) for r in db.execute('SELECT d.id,d.filename,d.title,d.version,d.equipment,d.condition,d.published,d.sha256,d.updated_at,d.metadata,'
                '(SELECT count(*) FROM chunks c WHERE c.doc_id=d.id) chunks,'
                '(SELECT count(*) FROM chunks c WHERE c.doc_id=d.id AND c.vector IS NOT NULL AND c.embed_model=?) embedded '
                'FROM documents d ORDER BY d.published DESC,d.filename',(self.config['embedding']['model'],))]
        for r in result:r['metadata']=json.loads(r['metadata'])
        return result

    def document(self,doc_id):
        with self.db() as db:r=db.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
        if not r:raise ValueError('资料不存在')
        result=dict(r);result['metadata']=json.loads(result['metadata']);return result

    def publish(self,doc_id):
        with self.db() as db:
            if not db.execute('SELECT id FROM documents WHERE id=?',(doc_id,)).fetchone():raise ValueError('资料不存在')
            db.execute('UPDATE documents SET published=1 WHERE id=?',(doc_id,))

    def reindex(self):
        model=self.config['embedding']['model']
        with self.db() as db:
            rows=[dict(r) for r in db.execute('SELECT c.* FROM chunks c JOIN documents d ON d.id=c.doc_id WHERE d.published=1 AND (c.vector IS NULL OR c.embed_model!=?)',(model,))]
        count=0
        with self.model_lock:
            for i in range(0,len(rows),4):
                batch=rows[i:i+4];vectors=self.client.embed([r['heading']+'\n'+r['content'] for r in batch])
                with self.db() as db:
                    for r,v in zip(batch,vectors):
                        cosine(v,v)
                        db.execute('UPDATE chunks SET vector=?,embed_model=? WHERE id=?',(json.dumps(v),model,r['id']));count+=1
        return {'indexed':count,'model':model}

    def retrieve(self,question,conditions,semantic=True):
        with self.db() as db:
            rows=[dict(r) for r in db.execute('SELECT c.*,d.title,d.filename,d.version,d.equipment,d.condition,d.sha256,d.metadata source_metadata FROM chunks c JOIN documents d ON d.id=c.doc_id WHERE d.published=1 ORDER BY c.rowid')]
        rows=[r for r in rows if all(not conditions.get(k) or r[k]=='*' or r[k]==conditions[k] for k in ('equipment','condition'))]
        counts=[collections.Counter(tokens(r['heading']+' '+r['content'])) for r in rows]
        lengths=[sum(c.values()) for c in counts];avg=sum(lengths)/max(1,len(lengths)) or 1
        lexical=[];qt=set(tokens(question))
        df=collections.Counter(term for c in counts for term in c)
        idfs={term:math.log(1+(len(rows)-df[term]+0.5)/(df[term]+0.5)) for term in qt}
        for r,c,length in zip(rows,counts,lengths):
            score=0
            for term in qt:
                if c[term]:
                    score+=idfs[term]*c[term]*2.2/(c[term]+1.2*(0.25+0.75*length/avg))
            if score>0:lexical.append((r['id'],score))
        lexical.sort(key=lambda x:(-x[1],x[0]));dense=[];warnings=[]
        model=self.config['embedding']['model'];eligible=[r for r in rows if r['vector'] and r['embed_model']==model]
        if len(eligible)!=len(rows):warnings.append('有已发布资料尚未编码，请点击“更新向量索引”。')
        if semantic and eligible:
            try:
                qv=self.client.embed([question])[0]
                for r in eligible:
                    score=cosine(qv,json.loads(r['vector']))
                    if score>=self.config['embedding'].get('min_similarity',0.5):dense.append((r['id'],score))
                dense.sort(key=lambda x:(-x[1],x[0]))
            except Exception as e:warnings.append('语义检索失败，回退到词项检索：'+str(e)[:180])
        scores=collections.defaultdict(float);n=self.config['retrieval']['candidate_k']
        for ranking in (lexical[:n],dense[:n]):
            for i,(cid,_) in enumerate(ranking,1):scores[cid]+=1/(60+i)
        lookup={r['id']:r for r in rows};out=[];budget=self.config['retrieval']['max_evidence_chars'];seen=set()
        clause_groups=collections.defaultdict(list)
        for row in rows:
            um=json.loads(row['metadata']);row['_unit']=um
            if um.get('clause'):clause_groups[(row['doc_id'],um['clause'])].append(row)
        for cid in sorted(scores,key=lambda c:(-scores[c],c)):
            if cid in seen:continue
            r=lookup[cid]
            siblings=clause_groups.get((r['doc_id'],r['_unit'].get('clause')),[r])
            group=siblings if 1<len(siblings) and sum(len(x['content'])+1 for x in siblings)<=min(650,budget) else [r]
            content='\n'.join(x['content'] for x in group)
            if len(content)>budget:continue
            budget-=len(content);seen.update(x['id'] for x in group)
            out.append({k:r[k] for k in ('id','doc_id','title','filename','version','equipment','condition','sha256','location','heading','content')})
            out[-1]['content']=content
            out[-1]['citation']='E'+str(len(out))
            out[-1]['source_metadata']=json.loads(r['source_metadata'])
            um=dict(r['_unit']);um['clause_incomplete']=len(group)<len(siblings)
            um['parts']=[{'id':x['id'],'location':x['location'],'pdf_page':x['_unit'].get('pdf_page')} for x in group]
            pages=list(dict.fromkeys(x['_unit'].get('pdf_page') for x in group if x['_unit'].get('pdf_page')))
            if len(pages)>1:
                printed=list(dict.fromkeys(str(x['_unit']['printed_page']) for x in group if x['_unit'].get('printed_page')))
                out[-1]['location']='PDF第'+'、'.join(map(str,pages))+'页'+('（印刷第'+'、'.join(printed)+'页）' if printed else '')+' · 条款'+um.get('clause','')
                um['pdf_page']=pages[0];um['pdf_pages']=pages
            out[-1]['unit_metadata']=um
            if len(out)>=self.config['retrieval']['top_k']:break
        return out,warnings,{'lexical_candidates':len(lexical),'semantic_candidates':len(dense),'vector_ready':len(eligible)}

    def ask(self,question,conditions=None,signal_facts=None,generate=True):
        if not isinstance(question,str) or not 1<=len(question.strip())<=1500:raise ValueError('问题长度应为1–1500字符')
        if not isinstance(conditions or {},dict) or not isinstance(signal_facts or {},dict):raise ValueError('条件和信号事实必须为JSON对象')
        conditions=conditions or {};signal_facts=signal_facts or {}
        if len(json.dumps(signal_facts))>6000:raise ValueError('信号事实过长，请只传计算结果与来源')
        start=time.perf_counter()
        with self.model_lock:
            evidence,warnings,stats=self.retrieve(question,conditions)
            mode='缺少证据';usage={}
            if not evidence:
                answer='当前已发布且适用的资料中没有找到可用证据，请补充正式资料或明确设备、工况。不能据此判断故障或给出工程阈值。'
            else:
                answer='\n\n'.join(f'[{e["citation"]}] {e["content"]}' for e in evidence);mode='原文摘录'
                if generate:
                    try:answer,usage=self.client.generate(question,conditions,signal_facts,evidence);mode='本地模型生成'
                    except Exception as e:warnings.append('模型生成未成功，显示原文摘录：'+str(e)[:220])
        return {'answer':answer,'mode':mode,'evidence':evidence,'warnings':warnings,'signal_facts':signal_facts,
                'stats':{**stats,'elapsed_seconds':round(time.perf_counter()-start,2),'usage':usage},'model':self.config['llm']['model']}

    def status(self):
        docs=self.documents()
        live=[d for d in docs if d['published']]
        return {'documents':len(docs),'published':len(live),'chunks':sum(d['chunks'] for d in live),
                'embedded':sum(d['embedded'] for d in live),'body_han_chars':sum(d['metadata'].get('body_han_chars',0) for d in live),
                'llm_model':self.config['llm']['model'],'llm_url':self.config['llm']['base_url'],
                'embedding_model':self.config['embedding']['model'],'embedding_device':'CPU' if self.config['embedding'].get('cpu_only') else '自动',
                'note':('知识库为空，尚未入库资料。' if not live else '公开通用参考；机组专用资料尚待补充，工程适用性待核对' if any(d['metadata'].get('collection')=='首批公开通用参考' for d in live) else '用户提供资料；来源与工程适用性待核对')}
