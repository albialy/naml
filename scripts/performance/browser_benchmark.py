"""Run against local production builds; real API + synthetic data, no model calls.
Usage: python scripts/performance/browser_benchmark.py before_url after_url output.json
"""
import os
import json
import statistics
import sys
import time
import httpx
from playwright.sync_api import sync_playwright

result={'conditions':{'viewport':'390x844','cpu_slowdown':4,'latency_ms':150,'download_mbps':1.6,'upload_kbps':750,'cold_runs':5,'fixture':'2000 conversations; 1000 visible to signed-in user; 20 messages each','scope':'Local production build with synthetic SQLite data, not production RUM or model latency'},'versions':{}}
with sync_playwright() as p:
    for label,url in zip(['before','after'],sys.argv[1:3]):
        login=httpx.post(url+'/api/auth/login',json={'username':'admin','password':'admin123'},trust_env=False).json()
        trials=[]
        for n in range(5):
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH', '/usr/bin/chromium'),headless=True,args=['--no-sandbox', '--disable-dev-shm-usage', '--single-process', '--no-zygote'])
            context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,device_scale_factor=1)
            context.add_init_script('try { localStorage.setItem("token",'+json.dumps(login['access_token'])+');localStorage.setItem("user",'+json.dumps(json.dumps(login['user']))+'); } catch {}')
            page=context.new_page();errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            cdp=context.new_cdp_session(page)
            cdp.send('Emulation.setCPUThrottlingRate',{'rate':4})
            cdp.send('Network.enable')
            cdp.send('Network.emulateNetworkConditions',{'offline':False,'latency':150,'downloadThroughput':1.6*1024*1024/8,'uploadThroughput':750*1024/8,'connectionType':'cellular3g'})
            requests=[]
            page.on('request', lambda r:requests.append(r.url))
            page.add_init_script('window.__lcp=0; new PerformanceObserver(l=>{window.__lcp=l.getEntries().at(-1).startTime}).observe({type:"largest-contentful-paint",buffered:true});')
            start=time.perf_counter();page.goto(url,wait_until='load');page.get_by_text('من فكرة أولى، إلى خطوة واضحة.',exact=True).wait_for();page.wait_for_function("performance.getEntriesByType('resource').some(r => r.name.includes('/api/conversations'))");home=(time.perf_counter()-start)*1000
            page.wait_for_timeout(1000)
            cold=page.evaluate('''() => ({lcp:window.__lcp,resources:performance.getEntriesByType('resource').map(r=>({url:r.name,bytes:r.transferSize,type:r.initiatorType})),navigation:performance.getEntriesByType('navigation')[0].toJSON()})''')
            # Mobile navigation to history uses the real menu.
            page.get_by_role('button',name='فتح القائمة',exact=True).click()
            start=time.perf_counter();page.get_by_role('link',name='المحادثات',exact=True).click();page.get_by_role('heading',name='المحادثات المحفوظة').wait_for();page.get_by_placeholder('البحث في السجل...').wait_for();page.wait_for_timeout(1000)
            history=(time.perf_counter()-start)*1000-1000
            count_before=len([r for r in requests if '/api/conversations' in r])
            search=page.get_by_placeholder('البحث في السجل...')
            # Key-to-next-paint samples are synthetic responsiveness, NOT field INP.
            key_times=[]
            for key in '0999':
                search.focus();page.evaluate('window.__keyStart=performance.now()');page.keyboard.type(key);key_times.append(page.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()-window.__keyStart))))'))
            page.wait_for_timeout(800)
            trials.append({'home_load_ms':round(home,1),'lcp_ms':round(cold['lcp'],1),'initial_transfer_bytes':sum(r['bytes'] for r in cold['resources'])+cold['navigation']['transferSize'],'initial_js_transfer_bytes':sum(r['bytes'] for r in cold['resources'] if '.js' in r['url']),'initial_requests':len(cold['resources'])+1,'conversation_requests_home_to_history':count_before,'search_requests':len([r for r in requests if '/api/conversations' in r])-count_before,'history_navigation_ms':round(history,1),'key_to_paint_median_ms':round(statistics.median(key_times),1),'external_resource_count':sum(not r['url'].startswith(url) for r in cold['resources']),'errors':errors})
            print(label, n+1, trials[-1], flush=True)
            context.close()
            browser.close()
        keys=[k for k,v in trials[0].items() if isinstance(v,(int,float))]
        result['versions'][label]={'samples':trials,'median':{k:statistics.median(t[k] for t in trials) for k in keys}}
        print(label,result['versions'][label]['median'],flush=True)
open(sys.argv[3],'w').write(json.dumps(result,ensure_ascii=False,indent=2))
