"""Explicit text-adapter contract check; synthetic evidence, no database or imports."""
import argparse
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rag_system.config import load_config
from rag_system.models.client import OpenAIChatClient
from rag_system.models.streaming import Cancellation, GenerationCancelled


def check(config):
    client = OpenAIChatClient(config)
    evidence = [{'doc_id':'contract-only','title':'Synthetic software fixture','version':'TEST-ONLY',
        'citation':'E1','equipment':'','condition':'','location':'fixture paragraph 1',
        'content':'This is synthetic software test data. The fixture inspection interval is 17 days.',
        'source_metadata':{'language':'en','source_kind':'example'}}]
    results = []
    def run(name, fn):
        start=time.monotonic()
        reason = ''
        try:
            if not fn():
                reason = 'unexpected_result'
        except HTTPError as error:
            reason = f'http_{error.code}'
        except TimeoutError:
            reason = 'timeout'
        except URLError as error:
            reason = 'timeout' if isinstance(error.reason, TimeoutError) else 'connection_failed'
        except Exception as error:
            cause = error.__cause__
            reason = f'http_{cause.code}' if isinstance(cause, HTTPError) else type(error).__name__
        results.append({'check':name,'status':'failed' if reason else 'passed',
                        'seconds':round(time.monotonic()-start,2), **({'reason':reason} if reason else {})})
    run('plain_chat',lambda: bool(client.generate_chat('Reply with OK.',{}, {})[0]))
    def cited():
        answer,_=client.generate('According to the synthetic fixture, what is the inspection interval?',{}, {},evidence)
        return '[E1]' in answer and '17' in answer
    run('evidence_citation',cited)
    def stream():
        chunks=[]
        answer,_=client.generate_chat('Reply with OK.',{}, {},on_delta=chunks.append)
        return bool(chunks) and bool(answer)
    if config['llm'].get('streaming',True):run('sse_output',stream)
    else:results.append({'check':'sse_output','status':'not_requested','seconds':0})
    def cancelled():
        signal=Cancellation();signal.cancel()
        try:client.generate_chat('Reply with OK.',{}, {},cancel=signal)
        except GenerationCancelled:return True
        return False
    run('cancel_before_request',cancelled)
    def stop_stream():
        signal=Cancellation();received=[]
        def on_delta(text):
            received.append(bool(text));signal.cancel()
        try:client.generate_chat('List the integers from 1 to 1000, one per line.',{}, {},on_delta=on_delta,cancel=signal)
        except GenerationCancelled:return bool(received)
        return False
    if config['llm'].get('streaming',True):run('cancel_during_stream',stop_stream)
    else:results.append({'check':'cancel_during_stream','status':'not_requested','seconds':0})
    return {'model':config['llm']['model'],'checks':results,'passed':all(x['status'] in ('passed','not_requested') for x in results),
            'scope':'Synthetic adapter checks only; no engineering accuracy, immediate GPU reclamation or real monitoring acceptance.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if not output.is_relative_to((ROOT/'output').resolve()) or output.exists():
        parser.error('Use a new file under output; existing reports are never overwritten.')
    report=check(load_config(args.config))
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    sys.exit(0 if report['passed'] else 1)
