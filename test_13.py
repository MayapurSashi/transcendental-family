import os,tempfile,time,base64
with tempfile.TemporaryDirectory() as d:
 os.environ['TF_DB']=d+'/test.db';os.environ.pop('DATABASE_URL',None)
 import server as s
 s.init()
 with s.conn() as c:
  a=s.create_account(c,'admin@example.test','SamplePassword123','admin',1)
  secret=base64.b32encode(b'12345678901234567890').decode();step=int(time.time())//30
  assert s.totp(secret,1)=='287082';print('PASS TOTP known vector')
  s.q(c,'insert into admin_mfa values(?,?,?)',(a,secret,step-1));u={'id':a}
  assert not s.verify_mfa(c,u,'bad');print('PASS invalid MFA rejected')
  code=s.totp(secret,step);assert s.verify_mfa(c,u,code);assert not s.verify_mfa(c,u,code);print('PASS MFA replay rejected')
  s.q(c,'insert into mfa_recovery values(?,?)',(a,s.tokenhash('test-recovery')));assert s.verify_mfa(c,u,'test-recovery');assert not s.verify_mfa(c,u,'test-recovery');print('PASS recovery code single use')
