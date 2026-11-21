"""Render a bounded original PDF page; never alter the retained original."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

from pypdf import PdfReader

RENDER_SLOTS = threading.BoundedSemaphore(2)


def render_original_page(original, expected_sha256, page, cache, renderer=''):
    original=Path(original)
    if original.suffix.lower()!='.pdf':raise ValueError('页图预览仅支持PDF原件')
    if page<1:raise ValueError('PDF页码必须从1开始')
    if hashlib.sha256(original.read_bytes()).hexdigest()!=expected_sha256:raise ValueError('原件指纹不匹配，停止预览')
    if page>len(PdfReader(original).pages):raise ValueError('PDF页码超出原件范围')
    folder=Path(cache)/expected_sha256;target=folder/f'page-{page}-1800.png'
    if target.is_file() and target.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):return target
    binary=renderer or shutil.which('pdftoppm')
    if not binary or not Path(binary).is_file():raise RuntimeError('本机未配置PDF页图组件，请在新窗口打开原件')
    if not RENDER_SLOTS.acquire(timeout=2):raise RuntimeError('原页预览正在处理，请稍后重试或打开原件')
    try:
        folder.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='render-',dir=folder) as temp:
            prefix=Path(temp)/'page'
            try:
                result=subprocess.run([str(binary),'-f',str(page),'-l',str(page),'-singlefile','-scale-to','1800','-png',str(original),str(prefix)],
                    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except (OSError,subprocess.TimeoutExpired) as error:raise RuntimeError('原页预览未完成，请在新窗口打开原件') from error
            rendered=prefix.with_suffix('.png')
            if result.returncode or not rendered.is_file() or not rendered.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):
                raise RuntimeError('原页预览未完成，请在新窗口打开原件')
            os.replace(rendered,target)
        return target
    finally:RENDER_SLOTS.release()
