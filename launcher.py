"""Start/stop this local deployment, without global PATH or service changes."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
import webbrowser
import winreg

ROOT=Path(__file__).resolve().parent
CFG=json.loads((ROOT/'config.json').read_text(encoding='utf-8'))
RUNTIME=Path(CFG['runtime'])
LOGS=RUNTIME/'logs';LOGS.mkdir(parents=True,exist_ok=True)
STATE=LOGS/'processes.json'
URL=f'http://{CFG["host"]}:{CFG["port"]}'
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ready(url):
    try:
        with OPENER.open(url,timeout=2) as r:return r.status==200
    except Exception:return False


def fingerprint(pid):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    h=kernel.OpenProcess(0x1000,False,pid)
    if not h:return None
    try:
        size=wintypes.DWORD(32768);path=ctypes.create_unicode_buffer(size.value)
        times=[ctypes.c_ulonglong() for _ in range(4)]
        if not kernel.QueryFullProcessImageNameW(h,0,path,ctypes.byref(size)):return None
        if not kernel.GetProcessTimes(h,*[ctypes.byref(t) for t in times]):return None
        return {'pid':pid,'exe':path.value,'created':times[0].value}
    finally:kernel.CloseHandle(h)


def start():
    env=os.environ.copy()
    env.update(OLLAMA_MODELS=str(RUNTIME/'models'),OLLAMA_HOST='127.0.0.1:11434',
               OLLAMA_CONTEXT_LENGTH='4096',OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='2',
               OLLAMA_FLASH_ATTENTION='1',OLLAMA_KV_CACHE_TYPE='q8_0',OLLAMA_NO_CLOUD='1',
               NO_PROXY='127.0.0.1,localhost')
    # Honor the user's existing proxy only for public weight downloads.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Internet Settings') as key:
            enabled=winreg.QueryValueEx(key,'ProxyEnable')[0]
            proxy=winreg.QueryValueEx(key,'ProxyServer')[0]
        if enabled and proxy and '=' not in proxy:env['HTTPS_PROXY']=proxy if '://' in proxy else 'http://'+proxy
    except OSError:pass
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    start_postgresql(state,env)
    services=[('ollama',[str(RUNTIME/'ollama/ollama.exe'),'serve'],'http://127.0.0.1:11434/api/version'),
              ('app',[str(RUNTIME/'venv/Scripts/python.exe'),str(ROOT/'app.py')],URL+'/api/status'),
              ('worker',[str(RUNTIME/'venv/Scripts/python.exe'),'-B',str(ROOT/'backend/manage.py'),'rag_worker'],URL+'/api/worker-health')]
    for name,command,health in services:
        record=state.get(name)
        stale_worker=(name=='worker' and record and fingerprint(record['pid'])!=record)
        if ready(health) and not stale_worker:
            if name=='ollama':ensure_model_alias(env)
            continue
        with (LOGS/(name+'.out.log')).open('ab') as out,(LOGS/(name+'.err.log')).open('ab') as err:
            p=subprocess.Popen(command,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP,close_fds=True)
        state[name]=fingerprint(p.pid)
        STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
        healthy=False
        for _ in range(80):
            healthy=ready(health)
            if healthy:break
            if p.poll() is not None:raise RuntimeError(f'{name} failed; check {LOGS}')
            time.sleep(.5)
        if not healthy:raise RuntimeError(f'{name} timed out; check {LOGS}')
        if name=='ollama':
            ensure_model_alias(env)
        if name=='app':
            with OPENER.open(health,timeout=10) as response:worker=json.load(response).get('process_pid')
            if worker and worker!=p.pid:
                state['app_worker']=fingerprint(worker)
                STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Local RAG: '+URL)
    if '--no-browser' not in sys.argv:webbrowser.open(URL)


def ensure_model_alias(env):
    """Repair our named local alias from existing weights; never pull models."""
    if CFG['llm']['base_url'].rstrip('/')!='http://127.0.0.1:11434/v1' or CFG['llm']['model']!='rag-qwen3:8b':
        return
    with OPENER.open('http://127.0.0.1:11434/api/tags',timeout=5) as response:
        names={row['name'] for row in json.load(response)['models']}
    if CFG['llm']['model'] in names:return
    if 'qwen3:8b' not in names:
        raise RuntimeError('Local qwen3:8b weights are missing. No automatic download was attempted.')
    with (LOGS/'model-setup.log').open('ab') as log:
        subprocess.run([str(RUNTIME/'ollama/ollama.exe'),'create','rag-qwen3:8b','-f',str(ROOT/'Modelfile')],
            env=env,cwd=ROOT,stdout=log,stderr=log,check=True,timeout=90,
            creationflags=subprocess.CREATE_NO_WINDOW)


def start_postgresql(state,env):
    """Own only the portable cluster under this deployment's runtime."""
    for line in (ROOT/'.env').read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.startswith('#'):
            key,value=line.split('=',1);env.setdefault(key,value)
    cluster=RUNTIME/'postgres-data'
    binary=RUNTIME/'postgresql-17.12/pgsql/bin/pg_ctl.exe'
    check=subprocess.run([str(binary),'status','-D',str(cluster)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    if check.returncode:
        with (LOGS/'postgres-control.log').open('ab') as log:
            subprocess.run([str(binary),'start','-D',str(cluster),'-l',str(LOGS/'postgresql.log'),'-w'],
                env=env,stdout=log,stderr=log,stdin=subprocess.DEVNULL,check=True,timeout=45,
                creationflags=subprocess.CREATE_NO_WINDOW)
    pid=int((cluster/'postmaster.pid').read_text().splitlines()[0])
    record=fingerprint(pid)
    if not record or Path(record['exe']).resolve()!=binary.with_name('postgres.exe').resolve():
        raise RuntimeError('PostgreSQL process identity does not match this deployment')
    state['postgresql']=record
    STATE.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')


def stop():
    if not STATE.exists():print('No processes recorded by this launcher.');return
    state=json.loads(STATE.read_text(encoding='utf-8'))
    # Unload our configured models before stopping our recorded Ollama process.
    if 'ollama' in state and state['ollama'] and fingerprint(state['ollama']['pid'])==state['ollama']:
        for model in (CFG['llm']['model'],CFG['embedding']['model']):
            try:
                req=urllib.request.Request('http://127.0.0.1:11434/api/generate',json.dumps({'model':model,'keep_alive':0}).encode(),{'Content-Type':'application/json'})
                OPENER.open(req,timeout=15).close()
            except Exception:pass
    for name in ('worker','app_worker','app','ollama'):
        record=state.get(name)
        if record and fingerprint(record['pid'])==record:
            os.kill(record['pid'],15);print('Stopped '+name)
    record=state.get('postgresql')
    if record and fingerprint(record['pid'])==record:
        with (LOGS/'postgres-control.log').open('ab') as log:
            subprocess.run([str(RUNTIME/'postgresql-17.12/pgsql/bin/pg_ctl.exe'),'stop','-D',str(RUNTIME/'postgres-data'),'-m','fast','-w'],
                stdout=log,stderr=log,check=True,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW)
    STATE.write_text('{}',encoding='utf-8')


if __name__=='__main__':
    try:stop() if '--stop' in sys.argv else start()
    except Exception as e:print(str(e));sys.exit(1)
