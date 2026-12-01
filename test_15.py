import os,tempfile,threading,urllib.request,urllib.error,http.cookiejar,json,io,base64
from PIL import Image
with tempfile.TemporaryDirectory() as d:
 os.environ.pop('DATABASE_URL',None);os.environ.update(TF_DB=d+'/test.db',TF_MEDIA_MODE='local',TF_MEDIA_DIR=d+'/media')
 import server as s
 s.init()
 with s.conn() as c:
  ids={r:s.create_account(c,r+'@example.test','SamplePassword123',role,1) for r,role in [('admin','admin'),('devotee','devotee'),('mentor','mentor'),('other','devotee')]}
  s.q(c,'update accounts set mentor=? where id=?',(ids['mentor'],ids['devotee']))
 h=s.ThreadingHTTPServer(('127.0.0.1',0),s.H);threading.Thread(target=h.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(h.server_port)
 def client(role=None):
  op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
  def req(path,data=None,expect=200,raw=False):
   r=urllib.request.Request(base+'/api/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json','Origin':base})
   try:res=op.open(r)
   except urllib.error.HTTPError as e:res=e
   assert res.code==expect,(path,res.code,expect,res.read());return res.read() if raw else json.load(res)
  if role:req('login',{'email':role+'@example.test','password':'SamplePassword123'})
  return req
 a,u,o=map(client,['admin','devotee','other']);anon=client();prefix='education/'
 sample={'title':'Fictional test lesson','category':'TFTD','source':'Test fixture only','text':'Sample','language':'English'}
 anon(prefix+'library',expect=401);u(prefix+'import',{'resources':[sample]},403);print('PASS education authorization')
 assert a(prefix+'import',{'resources':[sample]})['imported']==1;assert a(prefix+'import',{'resources':[sample]})['duplicates']==1;print('PASS resource import and duplicate prevention')
 a(prefix+'import',{'resources':[dict(sample,url='javascript:alert(1)')]},400);print('PASS unsafe resource link rejected')
 r=u(prefix+'library')[0]['id'];u(prefix+'courses',{'title':'Test course','lessons':[r]},403);i=a(prefix+'courses',{'title':'Test course','lessons':[r]})['id'];print('PASS authorized course creation')
 u(prefix+'progress',{'course_id':i,'resource_id':r,'completed':True},403);u(prefix+'enrol',{'course_id':i});u(prefix+'progress',{'course_id':i,'resource_id':r,'completed':True});assert u(prefix+'courses')[0]['completed']==[r];assert o(prefix+'courses')[0]['completed']==[];print('PASS enrolment and isolated personal completion')
 u(prefix+'progress',{'course_id':i,'resource_id':r,'completed':False});assert u(prefix+'courses')[0]['completed']==[];print('PASS lesson reopening')
 h.shutdown();h.server_close()
