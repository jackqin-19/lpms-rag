"""Download only allowlisted official government publication attachments.

Keep original bytes, notification, page text and hashes. No model-generated text.
Run with D:\\RAGRuntime\\venv\\Scripts\\python.exe from the project root.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'knowledge_sources'
for name in ('originals','notices','extracted','units','reports'): (BASE/name).mkdir(parents=True,exist_ok=True)


class Links(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.current=None
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.current=[dict(attrs).get('href',''),'']
    def handle_data(self,text):
        if self.current:self.current[1]+=text
    def handle_endtag(self,tag):
        if tag=='a' and self.current:self.links.append(self.current);self.current=None


def download(url):
    if urllib.parse.urlparse(url).hostname not in ('www.mee.gov.cn','nnsa.mee.gov.cn'):
        raise ValueError('Source is not an allowlisted official publication')
    error=None
    for attempt in range(3):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (document research)','Accept':'*/*'})
            with urllib.request.urlopen(req,timeout=50) as response:
                if not urllib.parse.urlparse(response.url).hostname.endswith('.mee.gov.cn'):raise ValueError('Unexpected redirect host')
                content=response.read(32_000_001)
            if len(content)>32_000_000:raise ValueError('Publication exceeds collection size limit')
            return content
        except Exception as e:error=e;time.sleep(attempt+1)
    raise RuntimeError(str(error))


def collect(seed):
    row=dict(seed);sid=row['id']
    notice_file=BASE/'notices'/(sid+'.html')
    notice=notice_file.read_bytes() if notice_file.exists() else download(row['notice_url'])
    notice_file.write_bytes(notice)
    html=notice.decode('utf-8',errors='replace');parser=Links();parser.feed(html)
    matches=[urllib.parse.urljoin(row['notice_url'],href) for href,text in parser.links if row['link_text'] in re.sub(r'\s+','',text) and '.pdf' in href.lower()]
    if len(set(matches))!=1:raise ValueError(f'{sid}: expected one matching PDF attachment, found {matches}')
    row['download_url']=matches[0]
    stem=sid+'_'+row['code'].replace('/','-')
    original=BASE/'originals'/(stem+'.pdf')
    raw=original.read_bytes() if original.exists() else download(row['download_url'])
    if not raw.startswith(b'%PDF'):raise ValueError('Attachment is not a PDF')
    reader=PdfReader(io.BytesIO(raw));original.write_bytes(raw)
    pages=[{'pdf_page':i+1,'text':p.extract_text() or ''} for i,p in enumerate(reader.pages)]
    (BASE/'extracted'/(sid+'_pages.json')).write_text(json.dumps(pages,ensure_ascii=False,indent=2),encoding='utf-8')
    (BASE/'extracted'/(sid+'_raw.txt')).write_text('\n\n'.join(f'=== PDF第{p["pdf_page"]}页 ===\n{p["text"]}' for p in pages),encoding='utf-8')
    row.update(original_path=str(original.relative_to(ROOT)),sha256=hashlib.sha256(raw).hexdigest(),
               pages=len(pages),raw_han_chars=len(re.findall(r'[\u4e00-\u9fff]',''.join(p['text'] for p in pages))),
               extracted_empty_pages=[p['pdf_page'] for p in pages if not p['text'].strip()],
               collected_at=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'),
               publisher='国家核安全局',source_type='政府公布的核安全规定/导则原文',
               version_status='发布通知已核对；未作全量法律效力认定，工程适用性待项目方核对',
               rights_basis='政府公布的具有行政性质的官方文件；不代表网站所有内容均可复用',
               scope='公开通用参考。不得据此推定具体机组的LPMS阈值、传感器参数或处置步骤。',
               state='downloaded_pending_extraction_review')
    return row


def main():
    seeds=json.loads((BASE/'sources_seed.json').read_text(encoding='utf-8'));rows=[];errors=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures={pool.submit(collect,s):s for s in seeds}
        for future in as_completed(futures):
            s=futures[future]
            try:
                r=future.result();rows.append(r);print(json.dumps({'id':r['id'],'title':r['title'],'pages':r['pages'],'raw_han':r['raw_han_chars'],'empty_pages':r['extracted_empty_pages']},ensure_ascii=False),flush=True)
            except Exception as e:errors.append({'id':s['id'],'error':str(e)});print(s['id']+' ERROR '+str(e),flush=True)
    rows.sort(key=lambda r:r['id'])
    (BASE/'registry.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    (BASE/'reports/download_errors.json').write_text(json.dumps(errors,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Downloaded {len(rows)}; raw Han characters {sum(r["raw_han_chars"] for r in rows)}; errors {len(errors)}',flush=True)


if __name__=='__main__':main()
