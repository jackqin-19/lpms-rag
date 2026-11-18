import base64
import json
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from rag import Rag, ROOT

config=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
rag=Rag(config)
app=FastAPI(title='本地RAG Demo',description='仅用于资料检索与引用联调，非工程判据系统')


@app.middleware('http')
async def local_requests(request:Request,call_next):
    from fastapi.responses import JSONResponse
    if request.method=='POST' and request.headers.get('origin') and request.headers['origin']!='http://'+request.headers.get('host',''):
        return JSONResponse({'detail':'仅接受同源本地请求'},status_code=403)
    if int(request.headers.get('content-length','0'))>28_000_000:
        return JSONResponse({'detail':'请求超过大小限制'},status_code=413)
    return await call_next(request)


@app.get('/')
def home():return FileResponse(ROOT/'web/index.html')


@app.get('/api/status')
def status():return {**rag.status(),'process_pid':os.getpid()}


@app.get('/api/documents')
def documents():return rag.documents()


@app.get('/api/collection')
def collection():
    base=ROOT/'knowledge_sources'
    def read(name,default):
        path=base/name
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default
    return {'count':read('reports/body_count.json',{}),'sources':read('registry.json',[]),
            'pending':read('supplementary_sources.json',[]),'case_notice':read('case_notice.json',{})}


@app.get('/api/document/{doc_id}')
def document(doc_id:str):
    try:return rag.document(doc_id)
    except ValueError as e:raise HTTPException(404,str(e))


@app.get('/api/original/{doc_id}')
def original(doc_id:str):
    try:
        d=rag.document(doc_id)
        path=Path(rag.database).parent/'originals'/(d['sha256']+Path(d['filename']).suffix.lower())
        if not path.is_file():raise ValueError('原件不存在')
        return FileResponse(path,filename=d['filename'])
    except ValueError as e:raise HTTPException(404,str(e))


@app.post('/api/ingest')
def ingest(data:dict):
    try:
        raw=base64.b64decode(data['content_base64'],validate=True)
        return rag.ingest(data['filename'],raw,data.get('title',''),data.get('version',''),data.get('equipment','*'),data.get('condition','*'))
    except (ValueError,KeyError,TypeError) as e:raise HTTPException(400,str(e))
    except Exception as e:raise HTTPException(400,'正文提取失败，请核对文件格式、加密状态与内容：'+str(e)[:200])


@app.post('/api/publish')
def publish(data:dict):
    if data.get('reviewed') is not True:raise HTTPException(400,'请先核对正文、来源、版本及适用条件')
    try:rag.publish(data.get('document_id',''));return {'published':True}
    except ValueError as e:raise HTTPException(400,str(e))


@app.post('/api/reindex')
def reindex():
    try:return rag.reindex()
    except Exception as e:raise HTTPException(503,str(e)[:500])


@app.post('/api/ask')
def ask(data:dict):
    try:return rag.ask(data.get('question',''),data.get('known_conditions'),data.get('signal_facts'),data.get('generate',True))
    except ValueError as e:raise HTTPException(400,str(e))


if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host=config['host'],port=config['port'])
