"""Collect a public regulator incident bulletin, clearly distinct from a full case report."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from collect_sources import download
from rag import Rag

URL='https://nnsa.mee.gov.cn/ywdh/fyd/202406/t20240621_1076371.html'
TITLE='秦山核电厂1号机组下部堆内构件Ⅰ型支承柱锁紧螺母松脱运行事件（公开通报）'

class Body(HTMLParser):
    def __init__(self):super().__init__();self.depth=0;self.active=False;self.text=[];self.lines=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='div':
            if self.active:self.depth+=1
            elif 'TRS_Editor' in attrs.get('class',''):self.active=True;self.depth=1
        if self.active and (tag=='p' or (tag=='div' and self.depth==2)):self.text=[]
    def handle_data(self,data):
        if self.active:self.text.append(data)
    def handle_endtag(self,tag):
        if self.active and tag=='p':
            t=''.join(self.text).strip()
            if t:self.lines.append(t)
            self.text=[]
        if self.active and tag=='div':
            if self.depth==2:
                t=''.join(self.text).strip()
                if t:self.lines.append(t)
                self.text=[]
            self.depth-=1
            if self.depth==0:self.active=False


def main():
    base=ROOT/'knowledge_sources';raw=download(URL)
    parser=Body();parser.feed(raw.decode('utf-8'))
    # Keep factual event paragraphs only. Generic INES explanations are not padded into the case.
    paragraphs=[t for t in parser.lines if t.startswith('2024年6月5日') or t.startswith('根据《核动力厂营运单位核安全报告规定》')]
    if len(paragraphs)!=2:raise ValueError('Unexpected bulletin structure; manual check needed')
    original=base/'originals/C001_秦山锁紧螺母松脱公开通报.html';original.write_bytes(raw)
    sha=hashlib.sha256(raw).hexdigest()
    source={'id':'C001','title':TITLE,'code':'国家核安全局公开通报-2024-06-21','date':'2024-06-21','notice_url':URL,'download_url':URL,
            'category':'公开运行事件通报','purpose':'核实已披露的异物发现方式和确认事实，演示事件资料引用',
            'publisher':'国家核安全局','version_status':'2024-06-21历史事件通报，不是现行运行规程',
            'state':'public_bulletin_facts_only','collection':'公开事件通报（非完整案例）','body_han_chars':0,
            'scope':'通报记录视频检查发现与确认异物；未披露LPMS报警、波形、完整根因分析和纠正措施。不能推断由LPMS发现或作为本机组处置依据。',
            'sha256':sha,'original_path':str(original.relative_to(ROOT)),'included_in_body_count':False}
    units=[]
    for i,text in enumerate(paragraphs,1):
        units.append({'id':'C001-'+hashlib.sha256(text.encode()).hexdigest()[:16],'source_id':'C001','content':text,
                      'clause':f'正文第{i}段','heading':'公开通报所披露的事件事实','chapter':'公开通报','pdf_page':None,'printed_page':None,
                      'location':f'官方网页正文第{i}段','entity_type':'公开事件事实','review_state':'已对照官方通报；非完整案例分析报告',
                      'relations':{'source':'C001'},'content_sha256':hashlib.sha256(text.encode()).hexdigest()})
    (base/'extracted/C001_body.txt').write_text('\n\n'.join(paragraphs),encoding='utf-8')
    (base/'case_notice.json').write_text(json.dumps(source,ensure_ascii=False,indent=2),encoding='utf-8')
    (base/'case_units.jsonl').write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in units)+'\n',encoding='utf-8')
    cfg=json.loads((ROOT/'config.json').read_text(encoding='utf-8'));rag=Rag(cfg)
    print(rag.ingest_prepared(source,units,raw),flush=True)
    print('Public incident bulletin saved; excluded from the 100,000-character count.',flush=True)


if __name__=='__main__':main()
