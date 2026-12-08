"""API timings against synthetic local servers; no external model calls."""
import json,sys,time,statistics
from concurrent.futures import ThreadPoolExecutor
import httpx
output={}
for label,url in zip(['before','after'],sys.argv[1:3]):
    with httpx.Client(base_url=url,trust_env=False,timeout=60) as client:
        login=client.post('/api/auth/login',json={'username':'admin','password':'admin123'}).json()
        client.headers['Authorization']='Bearer '+login['access_token']
        client.get('/api/conversations')
        samples=[]
        for _ in range(25):
            start=time.perf_counter();response=client.get('/api/conversations');samples.append((time.perf_counter()-start)*1000)
            response.raise_for_status()
        def request(_):
            started=time.perf_counter();r=client.get('/api/conversations');return {'ms':(time.perf_counter()-started)*1000,'status':r.status_code}
        start=time.perf_counter()
        with ThreadPoolExecutor(max_workers=10) as pool:load=list(pool.map(request,range(50)))
        seconds=time.perf_counter()-start
        output[label]={'serial_median_ms':round(statistics.median(samples),2),'serial_p95_ms':round(sorted(samples)[23],2),'decoded_response_bytes':len(response.content),'wire_body_bytes':int(response.headers.get('content-length',len(response.content))),'rows':len(response.json()),'load_concurrency':10,'load_requests':50,'load_seconds':round(seconds,2),'load_p95_ms':round(sorted(r['ms'] for r in load)[47],2),'load_failures':sum(r['status']!=200 for r in load)}
print(json.dumps(output,indent=2))
open(sys.argv[3],'w').write(json.dumps(output,indent=2))
