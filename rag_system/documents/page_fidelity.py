"""Compare source-page and exported-page render bytes using local Poppler."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def audit_page_renders(package, output, workers=3):
    package, output = Path(package).resolve(), Path(output).resolve()
    binary = shutil.which('pdftoppm')
    if not binary: raise ValueError('未找到pdftoppm；没有伪造原件页一致性结果')
    if output.exists(): raise ValueError('渲染检查目录已存在，请指定新目录')
    output.mkdir(parents=True)
    sources = {row['id']:row for row in json.loads((package/'metadata/sources.json').read_text(encoding='utf-8'))}
    attachments = json.loads((package/'metadata/attachments.json').read_text(encoding='utf-8'))
    unique = {row['file']:row for row in attachments if row.get('pdf_page')}
    def check(pair):
        name, row = pair; doc = sources[row['source_revision_id']]
        source, target = (package/doc['original_relative_path']).resolve(), (package/name).resolve()
        if not source.is_relative_to(package) or not target.is_relative_to(package): raise ValueError('附件路径越界')
        key = hashlib.sha256(name.encode()).hexdigest()[:16]
        paths = []
        for label, file, page in (('source',source,row['pdf_page']),('exported',target,1)):
            prefix = output/(key+'-'+label)
            result = subprocess.run([binary,'-f',str(page),'-l',str(page),'-singlefile','-scale-to','1000','-png',str(file),str(prefix)],
                stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode: raise ValueError('原页渲染失败：'+name)
            paths.append(prefix.with_suffix('.png'))
        hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
        return {'attachment_file':name,'original_sha256':doc['sha256'],'pdf_page':row['pdf_page'],
                'source_render_sha256':hashes[0],'exported_render_sha256':hashes[1],
                'render_equal':hashes[0]==hashes[1], 'scope':'页图字节一致，不证明工程内容正确或专业签收'}
    with ThreadPoolExecutor(max_workers=max(1,min(workers,4))) as executor:
        records = list(executor.map(check, sorted(unique.items())))
    report = {'passed':all(row['render_equal'] for row in records),'pages_checked':len(records),
              'renderer':'pdftoppm -scale-to 1000 -png','checks':records,'professional_acceptance':False}
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report
