"""OpenAI-compatible SSE transport and cooperative local cancellation."""
import json
import threading
import urllib.request
import urllib.parse


class GenerationCancelled(Exception):
    pass


class Cancellation:
    def __init__(self):
        self.event = threading.Event()
        self._response = None
        self._lock = threading.Lock()

    def check(self):
        if self.event.is_set():
            raise GenerationCancelled('生成已停止')

    def bind(self, response):
        with self._lock:
            self._response = response
        self.check()

    def cancel(self):
        self.event.set()
        # Reading is bounded by the inference request timeout. Closing on a
        # separate thread avoids blocking the cancellation HTTP response.
        with self._lock:
            response = self._response
        if response:
            threading.Thread(target=response.close, daemon=True).start()


class VisibleText:
    """Suppress think tags even when a tag arrives across several chunks."""
    def __init__(self):
        self.buffer = ''
        self.thinking = False

    def feed(self, text, final=False):
        self.buffer += text
        output = ''
        while self.buffer:
            marker = '</think>' if self.thinking else '<think>'
            position = self.buffer.find(marker)
            if position >= 0:
                if not self.thinking:
                    output += self.buffer[:position]
                self.buffer = self.buffer[position + len(marker):]
                self.thinking = not self.thinking
                continue
            keep = 0
            if not final:
                for size in range(1, min(len(marker), len(self.buffer)) + 1):
                    if marker.startswith(self.buffer[-size:]):
                        keep = size
            safe = self.buffer[:-keep] if keep else self.buffer
            if not self.thinking:
                output += safe
            self.buffer = self.buffer[-keep:] if keep else ''
            break
        return output


def stream_completion(url, payload, key, timeout, on_delta, cancel=None):
    cancel = cancel or Cancellation()
    cancel.check()
    request = urllib.request.Request(url, json.dumps({**payload, 'stream': True}, ensure_ascii=False).encode(),
        {'Content-Type': 'application/json', **({'Authorization': 'Bearer ' + key} if key else {})})
    host = urllib.parse.urlparse(url).hostname
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if host in ('127.0.0.1', 'localhost', '::1') else urllib.request.build_opener()
    raw, usage, finish, received = '', {}, None, False
    visible = VisibleText()
    try:
        with opener.open(request, timeout=timeout) as response:
            cancel.bind(response)
            for line in response:
                cancel.check()
                line = line.decode('utf-8').strip()
                if not line or line.startswith(':'):
                    continue
                if not line.startswith('data:'):
                    raise RuntimeError('模型接口未返回兼容的流式响应；可使用普通问答接口核对模型服务')
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                part = json.loads(data)
                if part.get('error'):
                    raise RuntimeError('模型流式服务返回错误')
                usage = part.get('usage') or usage
                for choice in part.get('choices', []):
                    delta = choice.get('delta', {})
                    if delta.get('tool_calls') or delta.get('function_call'):
                        raise RuntimeError('不执行模型返回的工具请求')
                    finish = choice.get('finish_reason') or finish
                    text = delta.get('content') or ''
                    if text:
                        received = True
                        raw += text
                        if len(raw) > 24000:
                            raise RuntimeError('模型输出超过本轮长度限制')
                        shown = visible.feed(text)
                        if shown:
                            on_delta(shown)
            cancel.check()
    except Exception:
        cancel.check()
        raise
    finally:
        with cancel._lock:
            cancel._response = None
    tail = visible.feed('', final=True)
    if tail:
        on_delta(tail)
    if not received or finish is None:
        raise RuntimeError('模型流式响应中断，未收到完整结束标记')
    return {'choices': [{'message': {'content': raw}, 'finish_reason': finish}], 'usage': usage}
