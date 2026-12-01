import io, os, tempfile, unittest, json
from unittest.mock import patch
import deployment as d
import server
from wsgiref.util import setup_testing_defaults
class DeploymentTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.old=server.URL,server.DB;server.URL='';server.DB=self.tmp.name+'/test.db';server.init();self.addCleanup(self.reset)
  self.env=patch.dict(os.environ,{'TF_ORIGIN':'https://test.example','TF_DEPLOYMENT_ACK':'fictional-data-only'});self.env.start();self.addCleanup(self.env.stop)
 def reset(self):server.URL,server.DB=self.old
 def req(self,path,method='GET',data=None,headers=None):
  env={};setup_testing_defaults(env);raw=json.dumps(data).encode() if data is not None else b'';env.update(PATH_INFO=path,REQUEST_METHOD=method,CONTENT_LENGTH=str(len(raw)),CONTENT_TYPE='application/json',**{'wsgi.input':io.BytesIO(raw)})
  env.update(headers or {});result=[];body=b''.join(d.application(env,lambda status,h:result.extend([status,dict(h)])));return int(result[0].split()[0]),result[1],body
 def test_health(self):
  code,h,b=self.req('/healthz');self.assertEqual(code,200);self.assertEqual(json.loads(b),{'status':'ok'});self.assertEqual(h['Cache-Control'],'no-store')
 def test_health_failure(self):
  with patch.object(server,'conn',side_effect=RuntimeError('secret')):
   code,h,b=self.req('/healthz');self.assertEqual(code,503);self.assertNotIn(b'secret',b)
 def test_guard(self):
  with self.assertRaises(RuntimeError):d.validate()
  server.URL='postgresql://user:secret@host/db';d.validate()
  with patch.dict(os.environ,{'TF_ORIGIN':'http://test.example'}):
   with self.assertRaises(RuntimeError):d.validate()
 def test_headers(self):
  code,h,b=self.req('/');self.assertEqual(code,200);self.assertIn('frame-ancestors',h['Content-Security-Policy']);self.assertIn('Strict-Transport-Security',h);self.assertEqual(self.req('/offline-demo.html')[0],404)
 def test_auth(self):
  with server.conn() as c:server.create_account(c,'admin@example.test','SamplePassword123','admin',1)
  data={'email':'admin@example.test','password':'SamplePassword123'}
  self.assertEqual(self.req('/api/login','POST',data)[0],403)
  code,h,b=self.req('/api/login','POST',data,{'HTTP_ORIGIN':'https://test.example'});self.assertEqual(code,200,b);self.assertIn('; Secure',h['Set-Cookie']);cookie=h['Set-Cookie'].split(';')[0]
  code,h,b=self.req('/api/me',headers={'HTTP_COOKIE':cookie});self.assertEqual(code,200);self.assertEqual(json.loads(b)['role'],'admin')
 def test_limits(self):
  self.assertEqual(self.req('/','PUT')[0],405);self.assertEqual(self.req('/api/login','POST',headers={'CONTENT_LENGTH':str(d.MAX_BODY+1)})[0],413)
if __name__=='__main__':unittest.main(verbosity=2)
