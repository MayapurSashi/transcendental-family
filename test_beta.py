import os,tempfile,threading,urllib.request,urllib.error,http.cookiejar,json
with tempfile.TemporaryDirectory() as d:
 os.environ['TF_DB']=d+'/test.db';os.environ.pop('DATABASE_URL',None)
 import server
 server.init()
 with server.conn() as c:
  ids={r:server.create_account(c,r+'@example.test','SamplePassword123',role,approved) for r,role,approved in [('admin','admin',1),('mentor','mentor',1),('devotee','devotee',1),('other','devotee',1),('pending','devotee',0)]}
 h=server.ThreadingHTTPServer(('127.0.0.1',0),server.H);threading.Thread(target=h.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(h.server_port)
 def client():
  op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  def req(path,data=None,expect=200,origin=base):
   r=urllib.request.Request(base+'/api/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':origin})
   try:res=op.open(r)
   except urllib.error.HTTPError as e:res=e
   assert res.code==expect,(path,res.code,expect,res.read());return json.load(res)
  return req
 def login(r):
  c=client();c('login',{'email':r+'@example.test','password':'SamplePassword123'});return c
 def save(c,kind,payload,subject=None,expect=200):return c('records',{'kind':kind,'payload':payload,'subject':subject},expect)
 a,m,u,o,p=map(login,['admin','mentor','devotee','other','pending']);client()('records',expect=401);print('PASS unauthenticated blocked')
 p('records',expect=403);print('PASS pending account blocked')
 u('accounts',{'id':ids['other'],'role':'admin','approved':1},403);print('PASS privilege escalation blocked')
 a('accounts',{'id':ids['devotee'],'role':'devotee','approved':1,'mentor':ids['mentor']});print('PASS admin assignment')
 profile=save(u,'profile',{'title':'Sample','consent':True})['id'];print('PASS profile creation')
 assert any(r['id']==profile for r in m('records'));assert not o('records');print('PASS assigned profile visibility and unrelated isolation')
 assert len(a('mentor-history'))==1 and len(u('mentor-history'))==1 and not o('mentor-history');print('PASS assignment history isolation')
 assignment=save(m,'learning',{'title':'Read chapter'},ids['devotee'])['id']
 o('learning-progress',{'id':assignment,'completed':True},403);m('learning-progress',{'id':assignment,'completed':True},403);print('PASS unauthorized assignment completion blocked')
 u('learning-progress',{'id':assignment,'completed':True});assert next(r for r in m('records') if r['id']==assignment)['completion'];print('PASS learner completion visible to assigned mentor')
 u('learning-progress',{'id':assignment,'completed':False});assert not next(r for r in u('records') if r['id']==assignment)['completion'];print('PASS learner can reopen assignment')
 m('delete',{'id':assignment});assert all(r['id']!=assignment for r in u('records'));print('PASS assignment deletion removes progress')
 j=save(u,'journal',{'title':'Private','notes':'Sample'})['id'];assert all(r['id']!=j for c in [m,a,o] for r in c('records'));print('PASS journal privacy')
 care=save(m,'meeting',{'title':'Meeting'},ids['devotee'])['id'];assert any(r['id']==care for r in u('records'));assert all(r['id']!=care for c in [a,o] for r in c('records'));print('PASS care visibility')
 save(m,'meeting',{'title':'Wrong subject'},ids['other'],403);print('PASS unassigned mentor write blocked')
 u('records',{'id':profile,'kind':'profile','payload':{'title':'Sample','consent':False}});assert all(r['id'] not in [profile,care] for r in m('records'));print('PASS consent revocation')
 save(u,'announcement',{'title':'Unauthorized'},expect=403);save(a,'announcement',{'title':'Sample notice'});assert any(r['kind']=='announcement' for r in u('records'));print('PASS shared content permissions')
 o('delete',{'id':j},403);print('PASS unrelated deletion blocked')
 u('records',{'kind':'journal','payload':{'title':'Bad origin'}},403,origin='https://example.test');print('PASS cross-origin write blocked')
 assert a('audit');print('PASS audit log')
 u('logout',{});u('records',expect=401);print('PASS logout invalidates session')
 # Additional security regression checks
 server.ATTEMPTS.clear()
 a('accounts',{'id':ids['devotee'],'role':'devotee','approved':1,'mentor':ids['mentor']})
 u=login('devotee');u('records',{'id':profile,'kind':'profile','payload':{'title':'Sample','consent':True}})
 a('accounts',{'id':ids['devotee'],'role':'devotee','approved':0,'mentor':ids['mentor']});u('records',expect=401);assert all(r['id']!=profile for r in m('records'));print('PASS suspended account session revoked and profile hidden')
 a('accounts',{'id':ids['devotee'],'role':'devotee','approved':1,'mentor':ids['mentor']});u=login('devotee')
 a('accounts',{'id':ids['mentor'],'role':'devotee','approved':1});m('records',expect=401);assert next(x for x in a('accounts') if x['id']==ids['devotee'])['mentor']=='';print('PASS mentor demotion removes assignments and sessions')
 u('password',{'old':'wrong','new':'NewSamplePassword123'},403);u('password',{'old':'SamplePassword123','new':'NewSamplePassword123'});u('records',expect=401);print('PASS password change revokes sessions')
 server.ATTEMPTS.clear();bad=client()
 for _ in range(8):bad('login',{'email':'other@example.test','password':'wrong'},401)
 bad('login',{'email':'other@example.test','password':'wrong'},429);print('PASS login throttling')
 from backup import backup,restore
 from pathlib import Path
 import sqlite3
 from contextlib import closing
 from cryptography.exceptions import InvalidTag
 source=Path(d)/'test.db';encrypted=Path(d)/'backup.enc';restored=Path(d)/'restored.db';backup(source,encrypted,'fictional backup passphrase')
 try:restore(encrypted,restored,'incorrect password');raise AssertionError('Wrong password accepted')
 except InvalidTag:pass
 assert not restored.exists();restore(encrypted,restored,'fictional backup passphrase')
 with closing(sqlite3.connect(restored)) as c:
  assert c.execute('select count(*) from accounts').fetchone()[0]==5
  assert c.execute('select count(*) from sessions').fetchone()[0]==0
 print('PASS authenticated encrypted backup and restore with session invalidation')
 h.shutdown();h.server_close()
