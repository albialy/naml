"""Functional mobile checks against a local after-build; model requests are stubbed."""
import json,os,sys,time,subprocess
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[3]
url='http://127.0.0.1:8103'
env=os.environ|{'NAML_DATA_DIR':str(root/'bench-after'),'STORAGE_BACKEND':'sqlite','NAML_RECOVER_INTERRUPTED':'false','GROQ_API_KEY':'','OPENROUTER_API_KEY':'','NVIDIA_API_KEY':''}
log=open(root/'ui-server.log','w')
server=subprocess.Popen([sys.executable,'-m','uvicorn','agent_system.api.main:app','--host','127.0.0.1','--port','8103'],cwd=root/'naml',env=env,stdout=log,stderr=log)
checks=[]
try:
    for _ in range(100):
        try:
            if httpx.get(url+'/health',trust_env=False).status_code==200:break
        except httpx.RequestError:pass
        time.sleep(.1)
    login=httpx.post(url+'/api/auth/login',json={'username':'admin','password':'admin123'},trust_env=False).json()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--single-process','--no-zygote','--disable-dev-shm-usage'])
        context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True)
        context.add_init_script('try {localStorage.setItem("token",'+json.dumps(login['access_token'])+');localStorage.setItem("user",'+json.dumps(json.dumps(login['user']))+');}catch{}')
        page=context.new_page();errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url+'/history')
        cards=page.locator('.grid.gap-4 > div')
        expect(cards).to_have_count(30)
        page.get_by_role('button',name='التالي',exact=True).click()
        expect(page.get_by_text('صفحة 2',exact=True)).to_be_visible();expect(cards).to_have_count(30)
        page.get_by_placeholder('البحث في السجل...').fill('0999')
        expect(cards).to_have_count(1);checks.append('pagination + debounced server search')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        checks.append('390px viewport: no horizontal overflow')
        page.goto(url+'/')
        keys=[]
        def fail(route):
            keys.append(route.request.headers.get('idempotency-key'))
            route.fulfill(status=503,content_type='application/json',body='{"detail":"اختبار انقطاع مؤقت"}')
        page.route('**/api/task',fail)
        box=page.get_by_role('textbox',name='رسالتك',exact=True)
        box.fill('رسالة اختبار لا ترسل إلى نموذج')
        page.locator('button[type=submit]').click()
        page.get_by_text('اختبار انقطاع مؤقت',exact=True).wait_for()
        expect(box).to_have_value('رسالة اختبار لا ترسل إلى نموذج')
        page.locator('button[type=submit]').click()
        page.wait_for_timeout(300)
        assert len(keys)==2 and keys[0] and keys[0]==keys[1]
        checks.append('503 retry keeps idempotency key and draft')
        page.unroute('**/api/task',fail)
        for path in ['/settings','/projects','/simulation','/admin']:
            page.goto(url+path);page.wait_for_timeout(500)
            assert page.locator('body').inner_text().strip()
        checks.append('settings/projects/simulation/admin lazy routes open')
        assert not errors, errors
        checks.append('no browser JavaScript exceptions')
        browser.close()
    print(json.dumps({'passed':checks},ensure_ascii=False,indent=2))
finally:
    server.terminate();server.wait(timeout=10)
