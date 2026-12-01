"""Local-only integration and concurrent HTTP smoke checks; no cloud traffic."""
import os,tempfile,unittest,threading,urllib.request,urllib.error,time,concurrent.futures,sqlite3
from unittest.mock import patch
import server as s
class AcceptanceTests(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  old=s.URL,s.DB;s.URL='';s.DB=tmp.name+'/acceptance.db';self.addCleanup(lambda:setattr(s,'URL',old[0]));self.addCleanup(lambda:setattr(s,'DB',old[1]));s.init()
  self.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.H);self.addCleanup(self.http.server_close);threading.Thread(target=self.http.serve_forever,daemon=True).start();self.addCleanup(self.http.shutdown);self.base=f'http://127.0.0.1:{self.http.server_port}'
 def get(self,path):
  try:r=urllib.request.urlopen(self.base+path,timeout=10)
  except urllib.error.HTTPError as e:r=e
  with r:return r.status,r.read(),r.headers
 def test_static_assets(self):
  for path in ('/','/app.js','/style.css','/manifest.webmanifest','/icon.svg','/sw.js'):
   code,body,headers=self.get(path);self.assertEqual(code,200);self.assertTrue(body);self.assertEqual(headers['X-Content-Type-Options'],'nosniff')
 def test_foreign_key_enforcement(self):
  with self.assertRaises(sqlite3.IntegrityError):
   with s.conn() as c:s.q(c,'insert into sessions values(?,?,?)',('fake','missing',9999999999))
 def test_concurrent_requests(self):
  paths=['/','/api/records']*20;start=time.perf_counter()
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(self.get,paths))
  self.assertEqual([x[0] for x in results],[200,401]*20)
  print(f'LOCAL HTTP SMOKE: 40 requests, 8 workers, {time.perf_counter()-start:.3f}s; static and unauthenticated only',flush=True)
 def test_schema_idempotence(self):
  with s.conn() as c:aid=s.create_account(c,'sample@example.test','SamplePassword123')
  s.init();s.init()
  with s.conn() as c:self.assertEqual(s.one(c,'select id from accounts where email=?',('sample@example.test',))['id'],aid)
if __name__=='__main__':unittest.main(verbosity=2)
