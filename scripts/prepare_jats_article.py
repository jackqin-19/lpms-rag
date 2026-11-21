"""Prepare licensed JATS prose/table/caption candidates; never publish or infer equations."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET


def text(node):
    return re.sub(r'\s+',' ',''.join(node.itertext())).strip() if node is not None else ''


def has_formula(node):
    return node is not None and any('math' in e.tag.lower() or e.tag in ('disp-formula','inline-formula') for e in node.iter())


def cell_text(node):
    def render(value):
        body=(value.text or '')+''.join(render(child)+(child.tail or '') for child in value)
        return ('_{'+body+'}') if value.tag=='sub' else ('^{'+body+'}') if value.tag=='sup' else body
    return re.sub(r'\s+',' ',render(node)).strip()


def sha(raw):return hashlib.sha256(raw).hexdigest()


def prepare(xml_path, pdf_path=None, carrier='xml'):
    xml_path=Path(xml_path);raw=xml_path.read_bytes();root=ET.fromstring(raw)
    if b'creativecommons.org/licenses/by/4.0' not in raw:
        raise ValueError('本工具仅处理原件明确标注CC BY 4.0的文章，其他使用条件需另行核对')
    meta=root.find('./front/article-meta')
    doi=next(e.text for e in meta.findall('article-id') if e.get('pub-id-type')=='doi')
    title=text(meta.find('./title-group/article-title')).lstrip('\ufeff')
    pages=[]
    if pdf_path:
        from pypdf import PdfReader
        pages=[p.extract_text() or '' for p in PdfReader(pdf_path).pages]
        if doi.lower() not in re.sub(r'\s+','',pages[0]).lower():raise ValueError('PDF首页未匹配XML登记DOI')
    if carrier=='pdf' and not pages:raise ValueError('PDF载体需要对应出版PDF')
    original=Path(pdf_path) if carrier=='pdf' else xml_path
    original_sha=sha(original.read_bytes())
    def locator_key(value):
        # For location only, never used to replace or verify technical symbols.
        return re.sub(r'[^\w]','',unicodedata.normalize('NFKC',value)).casefold()
    page_keys=[locator_key(p) for p in pages]
    def locate(value):
        key=locator_key(value)
        if len(key)<30:return []
        found=[]
        for index,key_page in enumerate(page_keys):
            if key[:60] in key_page or key[-60:] in key_page:found.append(index+1)
        return found if found and max(found)-min(found)<=1 else []
    units=[];excluded=[];inventory=[]
    def add(content,heading,parent,kind='literature_paragraph',node_id=None):
        if not content:return
        located=locate(content)
        sentences=re.split(r'(?<=[.!?])\s+(?=[A-Z])',content)
        chunks=[];current=''
        for sentence in sentences:
            if current and len(current)+len(sentence)>900:chunks.append(current);current=''
            current=(current+' '+sentence).strip()
        if current:chunks.append(current)
        for index,part in enumerate(chunks):
            metadata={'heading':heading,'chapter':heading,'parent_id':parent,'entity_type':kind,
                      'content_sha256':sha(part.encode()),'publisher_xml_sha256':sha(raw),
                      'publisher_xml_id':node_id,'source_incomplete':False}
            if carrier=='pdf' and located:metadata.update(pdf_page=located[0],pdf_pages=located)
            units.append({'heading':heading,'content':part,
                          'location':(f"PDF第{'、'.join(map(str,located))}页 · " if carrier=='pdf' and located else '出版XML · ')+heading+' · '+parent+f' · 片段{index+1}/{len(chunks)}',
                          'metadata':metadata})
    def section(sec,path):
        heading=' / '.join(path+[text(sec.find('title')).lstrip('\ufeff')]);sid=sec.get('id',heading)
        children=list(sec)
        for index,p in enumerate(sec.findall('p'),1):
            parent=f'jats:{sid}:p{index}'
            position=children.index(p)
            following=children[position+1] if position+1<len(children) and children[position+1].tag=='list' else None
            if has_formula(p) or has_formula(following):
                excluded.append({'locator':parent,'reason':'formula-bearing paragraph: preserve original, do not flatten symbols'})
            elif text(p):
                content=text(p)
                if following is not None:
                    content+='\n'+'\n'.join(text(item) for item in following.findall('list-item'))
                add(content,heading,parent,node_id=p.get('id'))
        for child in sec.findall('sec'):section(child,path+[text(sec.find('title')).lstrip('\ufeff')])
    for sec in root.findall('./body/sec'):section(sec,[])
    for fig in root.findall('.//body//fig'):
        caption=(text(fig.find('label'))+' '+text(fig.find('caption'))).strip()
        found=locate(caption);node_id=fig.get('id')
        if not has_formula(fig.find('caption')):
            add(caption,'Figure caption',f'jats:{node_id}','figure_caption',node_id)
        else:excluded.append({'locator':node_id,'reason':'formula-bearing caption: original only'})
        inventory.append({'kind':'figure','label':text(fig.find('label')),'xml_id':node_id,'pdf_pages':found})
    for table in root.findall('.//body//table-wrap'):
        node_id=table.get('id');label=text(table.find('label'));inventory.append({'kind':'table','label':label,'xml_id':node_id,'pdf_pages':locate(text(table.find('caption')))})
        rows=table.findall('.//tr')
        if any(c.get('rowspan','1')!='1' or c.get('colspan','1')!='1' for r in rows for c in r):
            excluded.append({'locator':node_id,'reason':'merged table cells need separate review'});continue
        headers=[cell_text(c) for c in rows[0]] if rows else []
        for index,row in enumerate(rows[1:],1):
            if has_formula(row):
                excluded.append({'locator':f'{node_id}:row{index}','reason':'formula-bearing table row: original only'});continue
            cells=[cell_text(c) for c in row]
            if len(cells)!=len(headers) or not all(headers):
                excluded.append({'locator':f'{node_id}:row{index}','reason':'table header/row mismatch'});continue
            content=label+' '+text(table.find('caption'))+'\n'+'; '.join(h+' = '+v for h,v in zip(headers,cells))
            add(content,'Table row',f'jats:{node_id}:row{index}','table_row',node_id)
    for equation in root.findall('.//body//disp-formula'):
        inventory.append({'kind':'formula','xml_id':equation.get('id'),'label':text(equation.find('label')),
                          'status':'original_only_not_flattened'})
    # Link only actual caption locations in the same PDF original.
    if carrier=='pdf':
        for unit in units:
            refs=[]
            for item in inventory:
                label=item.get('label','')
                if label and label.rstrip('.') in unit['content'] and item.get('pdf_pages'):
                    refs.append({'label':label,'status':'located','locations':[
                        {'original_sha256':original_sha,'pdf_page':p,'kind':'publisher_pdf_page'} for p in item['pdf_pages']]})
            if refs:unit['metadata']['source_attachments']=refs
    return {'title':title,'doi':doi,'original_path':str(original),'original_sha256':original_sha,
            'xml_path':str(xml_path),'xml_sha256':sha(raw),'pdf_path':str(pdf_path) if pdf_path else None,
            'pdf_pages_total':len(pages) or None,'units':units,'excluded':excluded,'attachment_inventory':inventory,
            'license':'CC BY 4.0','professional_acceptance':False,'database_modified':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xml',type=Path,required=True);parser.add_argument('--pdf',type=Path)
    parser.add_argument('--carrier',choices=('xml','pdf'),default='xml');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('输出已存在，请另取名称保留历史')
    report=prepare(args.xml,args.pdf,args.carrier);args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'title':report['title'],'units':len(report['units']),'excluded':len(report['excluded']),'attachments':len(report['attachment_inventory']),'database_modified':False},ensure_ascii=False))
