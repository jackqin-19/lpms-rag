"""Deterministic, source-preserving knowledge extraction; no generated knowledge.

Count only deduplicated Chinese characters in unit.content. Source/heading/URL/
page labels and demo documents never contribute to the acceptance counter.
"""
import collections
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'knowledge_sources'
PRIMARY={'P001','P002','P003','P004','P005','P008'}
FIGURE_PAGES={'P002':{9,10,79},'P005':{13},'P008':{14}}
HAN=re.compile(r'[\u4e00-\u9fff]')
CLAUSE=re.compile(r'^((?:\d+\.){1,5}\d+)\s*(.*)')
MAJOR=re.compile(r'^(\d{1,2})\s+([\u4e00-\u9fff].{0,60})$')


def norm(text):return re.sub(r'\s+','',text)
def digest(text):return hashlib.sha256(norm(text).encode()).hexdigest()


def clean_page(text,title):
    result=[];printed=None
    raw_lines=text.splitlines()
    for index,raw in enumerate(raw_lines):
        line=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]','',raw).strip()
        if not line:continue
        if index<6 and re.fullmatch(r'[-—－–\s]*\d{1,3}[-—－–\s]*',line):
            printed=re.search(r'\d+',line).group();continue
        if index<4 and norm(line)==norm(title):continue
        if re.fullmatch(r'[IVXivx]{1,5}',line):continue
        if re.search(r'\.{5}|…{3}',line):continue
        result.append(line)
    return result,printed


def prepare_one(source):
    pages=json.loads((BASE/'extracted'/(source['id']+'_pages.json')).read_text(encoding='utf-8'))
    started=False;chapter='';section='';clause='';records=[];pending=[];context={}
    def flush():
        nonlocal pending
        if pending:
            content=''.join(pending).strip()
            if len(HAN.findall(content))>=8:
                records.append({**context,'content':content})
            pending=[]
    for page in pages:
        lines,printed=clean_page(page['text'],source['title'])
        if not started:
            if re.search(r'\.{5}|…{3}',page['text']):continue
            hit=next((i for i,l in enumerate(lines) if re.fullmatch(r'1\s*引\s*言',l)),None)
            if hit is None:continue
            started=True;lines=lines[hit:]
        # The feedback appendix is a multi-column evaluation table. Keep original,
        # but omit that layout from indexed prose until a table parser is verified.
        if source['id']=='P008' and page['pdf_page']>=16:break
        if page['pdf_page'] in FIGURE_PAGES.get(source['id'],set()):continue
        if re.search(r'\(cid:\d+\)|\ufffd',page['text']):raise ValueError(f'Unresolved PDF glyph in {source["id"]} p{page["pdf_page"]}')
        flush() # never merge across pages: every unit has one verifiable PDF locator
        for line in lines:
            major=MAJOR.match(line);number=CLAUSE.match(line)
            if major:
                flush();chapter=major.group(1)+' '+major.group(2);section=chapter;clause=major.group(1)
                continue
            if line.startswith('附录') or line=='名词解释':
                flush();chapter=line;section=line;clause='';continue
            if number:
                flush();clause=number.group(1)
                # Short numbered labels without terminal punctuation are section titles.
                if len(line)<43 and len(HAN.findall(number.group(2)))<=28 and not re.search(r'[。；：]',line) and len(clause.split('.'))<=2 and not re.search(r'本导则|本规定|应|必须|需要|适用于|营运单位',number.group(2)):
                    section=line
                    continue
            if not pending:
                context={'source_id':source['id'],'pdf_page':page['pdf_page'],'printed_page':printed,
                         'clause':clause,'chapter':chapter,'heading':section or chapter or source['title']}
            # Printed lines are dewrapped; sentence-preserving fragments remain <=380 chars.
            if pending and len(''.join(pending))+len(line)>380:flush()
            if not pending:
                context={'source_id':source['id'],'pdf_page':page['pdf_page'],'printed_page':printed,
                         'clause':clause,'chapter':chapter,'heading':section or chapter or source['title']}
            pending.append(line)
    flush()
    if not started:raise ValueError('Main body heading was not identified: '+source['id'])
    # For every unit, prove that it is a consecutive span of the original extracted
    # page after whitespace/control normalization. No unsupported paraphrase enters.
    for r in records:
        original=norm(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]','',pages[r['pdf_page']-1]['text']))
        if norm(r['content']) not in original:raise ValueError(f'Span not found: {source["id"]} page {r["pdf_page"]}')
    return records


def main():
    sources=json.loads((BASE/'registry.json').read_text(encoding='utf-8'))
    unique={};sentence_seen=set();stats=[];output=[];duplicates=[]
    for source in sources:
        if source['id'] not in PRIMARY:
            source['collection']='扩展储备（未入本批知识库，不计正文）';continue
        records=prepare_one(source);kept=[]
        for r in records:
            h=digest(r['content'])
            if h in unique:
                duplicates.append({'source_id':r['source_id'],'pdf_page':r['pdf_page'],'same_as':unique[h]});continue
            r.update(id=f'{source["id"]}-{h[:16]}',content_sha256=h,
                     source_title=source['title'],version=source['code'],source_url=source['download_url'],notice_url=source['notice_url'],
                     entity_type='原文知识片段',category=source['category'],scope=source['scope'],
                     review_state='原文跨度自动校验通过；图文抽查；待项目专业适用性审定',
                     attachments=[{'type':'原始PDF','path':source['original_path'],'sha256':source['sha256'],'pdf_page':r['pdf_page']}])
            unique[h]=r['id'];kept.append(r)
        for i,r in enumerate(kept):
            r['relations']={'source':source['id'],'section':r['heading'],'previous':kept[i-1]['id'] if i else None,
                            'next':kept[i+1]['id'] if i+1<len(kept) else None}
        unit_count=sum(len(HAN.findall(r['content'])) for r in kept)
        count=0
        for r in kept:
            for sentence in re.split(r'[。！？；]',r['content']):
                key=norm(sentence);han=len(HAN.findall(key))
                if han>=12 and key not in sentence_seen:count+=han;sentence_seen.add(key)
        source.update(collection='首批公开通用参考',state='prepared_source_spans_verified',knowledge_units=len(kept),body_han_chars=count,
                      extracted_body_han_chars=unit_count,excluded_figure_pages=sorted(FIGURE_PAGES.get(source['id'],set())),
                      extraction_note='移除封面目录、页眉页码和小标题；按整片段去重；计数字数另按至少12汉字的句子全库去重。图表页保留原件不入本批；P008仅取正文及附录1。')
        stats.append({'id':source['id'],'title':source['title'],'units':len(kept),'body_han_chars':count,
                      'extracted_body_han_chars':unit_count,'pages':source['pages'],'version':source['code']})
        (BASE/'units'/(source['id']+'.jsonl')).write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in kept)+'\n',encoding='utf-8')
        # MD is a readable companion, not the statistical input. All metadata is separated.
        blocks=[f'# {source["title"]}\n\n版本：{source["code"]}\n原文：{source["download_url"]}\n用途：公开通用参考，工程适用性待确认。\n']
        for r in kept:blocks.append(f'## {r["id"]} · {r["heading"]} · PDF第{r["pdf_page"]}页 · 条款{r["clause"]}\n\n{r["content"]}\n')
        (BASE/'units'/(source['id']+'.md')).write_text('\n'.join(blocks),encoding='utf-8');output+=kept
    total=sum(s['body_han_chars'] for s in stats)
    report={'count_basis':'仅 unit.content 内 U+4E00—U+9FFF 汉字；不计标题、元数据、目录、原件重复副本、示例、储备资料；先按去空白后的完整正文片段SHA-256去重，再仅累计至少12汉字且全库首次出现的句子。',
            'body_han_chars':total,'extracted_body_han_chars':sum(s['extracted_body_han_chars'] for s in stats),
            'knowledge_units':len(output),'unique_body_hashes':len(unique),'removed_duplicates':len(duplicates),
            'all_source_spans_verified':True,'target_reached':total>=100000,'sources':stats,
            'limitation':'达到公开参考正文数量，不代表采购方专业资料主体、机组适用性或合同验收已完成。'}
    (BASE/'registry.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')
    (BASE/'knowledge_units.jsonl').write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in output)+'\n',encoding='utf-8')
    (BASE/'reports/body_count.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    (BASE/'reports/duplicates.json').write_text(json.dumps(duplicates,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
