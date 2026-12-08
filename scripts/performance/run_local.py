"""Launch both local servers and the browser in one environment; clean up on exit."""
import os,subprocess,sys,time
from pathlib import Path
import httpx
root=Path(__file__).resolve().parents[3]
python=sys.executable
processes=[]
try:
    for label,folder,port in [('before','naml-baseline',8101),('after','naml',8102)]:
        env=os.environ|{'NAML_DATA_DIR':str(root/('bench-'+label)), 'STORAGE_BACKEND':'sqlite','NAML_RECOVER_INTERRUPTED':'false','NAML_API_RATE_PER_MINUTE':'10000','GROQ_API_KEY':'','OPENROUTER_API_KEY':'','NVIDIA_API_KEY':''}
        log=open(root/('server-'+label+'.log'),'w')
        processes.append(subprocess.Popen([python,'-m','uvicorn','agent_system.api.main:app','--host','127.0.0.1','--port',str(port)],cwd=root/folder,env=env,stdout=log,stderr=log))
        for _ in range(100):
            try:
                if httpx.get(f'http://127.0.0.1:{port}/health', trust_env=False).status_code==200: break
            except httpx.RequestError: pass
            time.sleep(.1)
    result=subprocess.run([python,str(Path(__file__).with_name('browser_benchmark.py')),'http://127.0.0.1:8101','http://127.0.0.1:8102',str(root/'browser-results.json')])
    if result.returncode: sys.exit(result.returncode)
    subprocess.run([python,str(Path(__file__).with_name('api_benchmark.py')),'http://127.0.0.1:8101','http://127.0.0.1:8102',str(root/'api-results.json')],check=True)
finally:
    for process in processes: process.terminate()
    for process in processes: process.wait(timeout=10)
