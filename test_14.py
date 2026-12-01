import os,tempfile,threading,urllib.request,urllib.error,http.cookiejar,json,io,base64
from PIL import Image
with tempfile.TemporaryDirectory() as d:
 os.environ.pop('DATABASE_URL',None);os.environ.update(TF_DB=d+'/test.db',TF_MEDIA_MODE='local',TF_MEDIA_DIR=d+'/media')
 import server as s
 s.init()
 with s.conn() as c:
  ids={r:s.create_account(c,r+'@example.test','SamplePassword123',role,1) for r,role in [('devotee','devotee'),('mentor','mentor'),('other','devotee')]}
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
 u,m,o=map(client,['devotee','mentor','other']);anon=client()
 b=io.BytesIO();Image.new('RGB',(1600,1200),'red').save(b,'PNG');encoded=base64.b64encode(b.getvalue()).decode()
 def upload(kind,data,expect=200):return u('media-upload',{'kind':kind,'title':'Sample','data':data},expect)
 i=upload('photo',encoded)['id'];path='media-file/'+i
 assert Image.open(io.BytesIO(u(path,raw=True))).size==(1024,768);print('PASS owner upload/download and image resize')
 anon(path,expect=401);o(path,expect=403);assert o('media')==[];print('PASS anonymous and unrelated access denied')
 m(path,expect=403);r=u('records',{'kind':'profile','payload':{'title':'Sample','consent':True}})['id'];assert m(path,raw=True);assert len(m('media'))==1;print('PASS mentor consent required')
 j=upload('document',base64.b64encode(b'%PDF-1.4\n%%EOF').decode())['id'];m('media-file/'+j,expect=403);print('PASS documents remain owner-only')
 u('records',{'id':r,'kind':'profile','payload':{'title':'Sample','consent':False}});m(path,expect=403);print('PASS consent withdrawal blocks media access')
 upload('photo',base64.b64encode(b'not image').decode(),400);print('PASS invalid image rejected')
 o('media-delete',{'id':i},403);u('media-delete',{'id':i});u(path,expect=403);assert not os.path.exists(d+'/media/'+i);print('PASS authorized deletion and object removal')
 h.shutdown();h.server_close()
