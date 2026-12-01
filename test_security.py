import os,tempfile,unittest,time,base64
from unittest.mock import patch
from cryptography.fernet import Fernet
import server as s,security
class SecurityTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  old=s.URL,s.DB;s.URL='';s.DB=self.tmp.name+'/test.db';self.addCleanup(lambda:setattr(s,'URL',old[0]));self.addCleanup(lambda:setattr(s,'DB',old[1]));s.init()
  self.env=patch.dict(os.environ,{'TF_MFA_KEY':Fernet.generate_key().decode(),'TF_REQUIRE_ADMIN_MFA':'0'});self.env.start();self.addCleanup(self.env.stop)
  self.secret=base64.b32encode(b'12345678901234567890').decode()
  with s.conn() as c:self.a=s.create_account(c,'admin@example.test','SamplePassword123','admin',1)
 def test_cipher(self):
  sealed=security.seal(self.secret);self.assertNotIn(self.secret,sealed);self.assertEqual(security.unseal(sealed),self.secret)
  with patch.dict(os.environ,{'TF_MFA_KEY':Fernet.generate_key().decode()}):
   with self.assertRaises(Exception):security.unseal(sealed)
 def test_migration(self):
  with s.conn() as c:
   s.q(c,'insert into admin_mfa values(?,?,?)',(self.a,self.secret,0));s.q(c,'insert into sessions values(?,?,?)',('old',self.a,9999999999))
  security.migrate(s);security.migrate(s)
  with s.conn() as c:
   self.assertEqual(security.unseal(s.one(c,'select secret from admin_mfa')['secret']),self.secret);self.assertIsNone(s.one(c,'select token from sessions'))
 def test_strict_unenrolled(self):
  with patch.dict(os.environ,{'TF_REQUIRE_ADMIN_MFA':'1'}):
   with self.assertRaises(RuntimeError):security.enforce_startup(s)
   with s.conn() as c:self.assertFalse(s.verify_mfa(c,{'id':self.a},''))
 def test_strict_enrolled(self):
  with s.conn() as c:s.q(c,'insert into admin_mfa values(?,?,?)',(self.a,security.seal(self.secret),0));s.q(c,'insert into sessions values(?,?,?)',('old',self.a,9999999999))
  with patch.dict(os.environ,{'TF_REQUIRE_ADMIN_MFA':'1'}):
   security.enforce_startup(s)
   with s.conn() as c:
    self.assertIsNone(s.one(c,'select token from sessions'));self.assertTrue(s.verify_mfa(c,{'id':self.a},s.totp(self.secret,int(time.time())//30)))
 def test_indexes(self):
  s.init()
  with s.conn() as c:self.assertIsNotNone(s.one(c,"select name from sqlite_master where type='index' and name='sessions_expiry'"))
if __name__=='__main__':unittest.main(verbosity=2)
