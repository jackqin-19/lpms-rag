"""Extract explicitly selected PDF passages with exact anchors; never publish."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def prepare(path, selections):
    from pypdf import PdfReader
    path=Path(path);raw=path.read_bytes();reader=PdfReader(path)
    pages=[p.extract_text() or '' for p in reader.pages];units=[];checks=[]
    for selected in selections:
        first,last=selected['first_page'],selected['last_page']
        if not 1<=first<=last<=len(pages):raise ValueError('PDF选段页码越界')
        source='\n'.join(pages[first-1:last]);start=selected['start'];end=selected.get('end')
        if source.count(start)!=1 or (end and source.count(end)!=1):raise ValueError('选段锚点必须唯一：'+selected['id'])
        begin=source.index(start);finish=source.index(end,begin+len(start)) if end else len(source)
        exact=source[begin:finish].strip()
        # Repair only alphabetic line-wrap hyphenation, never numeric signs,
        # values, sub/superscripts, formula layout or table columns.
        content=re.sub(r'(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])','',exact)
        content=re.sub(r'\s+',' ',content).strip()
        if not content:raise ValueError('选段为空')
        pieces=[];current=''
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])',content):
            if current and len(current)+len(sentence)>950:pieces.append(current);current=''
            current=(current+' '+sentence).strip()
        if current:pieces.append(current)
        for index,part in enumerate(pieces):
            units.append({'content':part,'heading':selected['heading'],
                          'location':f'PDF第{first}'+(f'–{last}' if last!=first else '')+'页 · '+selected['heading']+f' · 片段{index+1}/{len(pieces)}',
                          'metadata':{'parent_id':selected['id'],'heading':selected['heading'],'chapter':selected['heading'],
                                      'pdf_page':first,'pdf_pages':list(range(first,last+1)),
                                      'entity_type':'literature_paragraph','content_sha256':hashlib.sha256(part.encode()).hexdigest(),
                                      'source_incomplete':False,'source_text_check':'exact_pdf_selection_with_alphabetic_linewrap_normalization'}})
        checks.append({'id':selected['id'],'pdf_pages':list(range(first,last+1)),
                       'raw_selected_sha256':hashlib.sha256(exact.encode()).hexdigest(),
                       'normalized_sha256':hashlib.sha256(content.encode()).hexdigest(),'characters':len(content)})
    return {'original_path':str(path),'original_sha256':hashlib.sha256(raw).hexdigest(),'pdf_pages_total':len(pages),
            'units':units,'source_checks':checks,'database_modified':False,'professional_acceptance':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True);parser.add_argument('--selections',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.exists():parser.error('输出已存在，请另取名称')
    result=prepare(args.input,json.loads(args.selections.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passages':len(result['source_checks']),'units':len(result['units']),'database_modified':False}))
