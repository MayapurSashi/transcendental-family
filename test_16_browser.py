import os,tempfile,threading
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as d:
 os.environ.pop('DATABASE_URL',None);os.environ['TF_DB']=d+'/test.db'
 import server as s
 s.init()
 with s.conn() as c:s.create_account(c,'admin@example.test','SamplePassword123','admin',1)
 h=s.ThreadingHTTPServer(('127.0.0.1',0),s.H);threading.Thread(target=h.serve_forever,daemon=True).start()
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);page=browser.new_page(viewport={'width':390,'height':844});page.goto(f'http://127.0.0.1:{h.server_port}')
  page.locator('[name=email]').fill('admin@example.test');page.locator('[name=password]').fill('SamplePassword123');page.get_by_role('button',name='Sign in',exact=True).click();page.get_by_role('heading',name='Administration dashboard').wait_for();print('PASS mobile viewport administrator login and dashboard')
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');print('PASS mobile viewport no horizontal overflow')
  page.locator('#preferences summary').click();page.locator('#theme').select_option('dark');page.locator('#font-size').select_option('extra');page.locator('#alignment').select_option('justify');page.reload();page.get_by_role('heading',name='Administration dashboard').wait_for();assert page.locator('html').get_attribute('data-theme')=='dark';assert page.locator('html').get_attribute('data-font-size')=='extra';assert page.locator('html').get_attribute('data-alignment')=='justify';print('PASS reading preferences persist after reload')
  page.locator('#nav-search').fill('spiritual learning');assert page.locator('#nav button:visible').count()==1;page.locator('#nav button:visible').click();page.get_by_role('heading',name='Spiritual learning',exact=True).wait_for();print('PASS module search and navigation')
  page.locator('#logout').click();page.locator('#auth').wait_for();assert not page.locator('#workspace').is_visible();print('PASS logout hides workspace')
  browser.close()
 h.shutdown()
