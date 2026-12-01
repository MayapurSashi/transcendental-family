import media, education, sys, security
import base64, struct, os, json, sqlite3, secrets, hashlib, hmac, time, re, threading
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parent
URL=os.getenv('DATABASE_URL',''); DB=os.getenv('TF_DB',str(ROOT/'local.db')); LOCK=threading.RLock()
KINDS={'profile','meeting','followup','care_plan','learning','review','journal','guidance','resource','course','group','congregation','family','service','event','announcement','prayer','homage','enrolment','calendar'}
SHARED={'resource','course','group','congregation','service','event','announcement','calendar'}
CARE={'meeting','followup','care_plan','learning','review','guidance'}
ROLES={'devotee','mentor','coordinator','admin'}
LOGIN_LIMIT=8
WINDOW=900
ATTEMPTS={}
RATE_LOCK=threading.Lock()
def rate_ok(key,c=None):
    if URL and c is not None and os.getenv("TF_DEPLOYMENT_ACK")=="fictional-data-only":
        bucket=int(time.time())//WINDOW
        digest=hashlib.sha256(json.dumps(key).encode()).hexdigest()
        q(c,"delete from rate_limits where bucket<?",(bucket-1,))
        row=one(c,"insert into rate_limits (digest,bucket,attempts) values (?,?,1) on conflict (digest,bucket) do update set attempts=rate_limits.attempts+1 where rate_limits.attempts<? returning attempts",(digest,bucket,LOGIN_LIMIT))
        return row is not None
    now=time.monotonic()
    with RATE_LOCK:
        for k in list(ATTEMPTS):
            if ATTEMPTS[k][0]+WINDOW<=now:del ATTEMPTS[k]
        if len(ATTEMPTS)>=10000 and key not in ATTEMPTS:return False
        start,n=ATTEMPTS.get(key,(now,0))
        if n>=LOGIN_LIMIT:return False
        ATTEMPTS[key]=(start,n+1);return True
@contextmanager
def conn():
    with LOCK:
        if URL:
            import psycopg
            from psycopg.rows import dict_row
            c=psycopg.connect(URL,row_factory=dict_row)
        else:
            c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON")
        try:
            yield c; c.commit()
        except: c.rollback(); raise
        finally: c.close()
def q(c,sql,args=()):return c.execute(sql.replace('?', '%s') if URL else sql,args)
def one(c,sql,args=()):
    r=q(c,sql,args).fetchone();return dict(r) if r else None
def allrows(c,sql,args=()):return [dict(r) for r in q(c,sql,args).fetchall()]
def init():
    with conn() as c:
        for s in (ROOT/'schema.sql').read_text().split(';'):
            if s.strip():q(c,s)
def pw(p,s):return hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def tokenhash(t):return hashlib.sha256(t.encode()).hexdigest()
def create_account(c,email,password,role='devotee',approved=0):
    email=email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or not 12<=len(password)<=200:raise ValueError('Valid email and password of 12–200 characters required')
    if one(c,'select id from accounts where email=?',(email,)):raise ValueError('Account already exists')
    i=secrets.token_hex(16);s=secrets.token_hex(16);q(c,'insert into accounts values(?,?,?,?,?,?,?)',(i,email,s,pw(password,s),role,approved,''));return i
def audit(c,u,action,target):q(c,'insert into audit values(?,?,?,?,?)',(secrets.token_hex(16),u['id'],action,target,int(time.time())))
def totp(secret,step):
    key=base64.b32decode(secret); digest=hmac.new(key,struct.pack('>Q',step),hashlib.sha1).digest(); offset=digest[-1]&15
    return str((struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000).zfill(6)
def verify_mfa(c,a,code):
    m=one(c,'select * from admin_mfa where account_id=?',(a['id'],))
    if not m:return not security.required()
    code=str(code or '').strip(); step=int(time.time())//30
    for t in range(step-1,step+2):
        if t>m['last_step'] and hmac.compare_digest(totp(security.unseal(m['secret']),t),code):
            return q(c,'update admin_mfa set last_step=? where account_id=? and last_step<?',(t,a['id'],t)).rowcount==1
    return q(c,'delete from mfa_recovery where account_id=? and digest=?',(a['id'],tokenhash(code))).rowcount==1
def allowed(u,r,accounts,write=False):
    if not u['approved']:return False
    if r['kind'] in SHARED:return not write or u['role']=='admin' or r['owner']==u['id'] and u['role'] in {'mentor','coordinator'}
    if r['kind']=='profile':
        if r['owner']==u['id']:return True
        if u['role']=='admin':return True
        return not write and u['role']=='mentor' and accounts.get(r['owner'],{}).get('approved')==1 and accounts.get(r['owner'],{}).get('mentor')==u['id'] and json.loads(r['payload']).get('consent') is True
    if r['owner']==u['id'] and (r['subject']==u['id'] or r['kind'] not in CARE):return True
    if r['kind'] in CARE:
        subject=accounts.get(r['subject'],{});return (not write and r['subject']==u['id']) or (u['role']=='mentor' and subject.get('mentor')==u['id'] and subject.get('approved')==1 and subject.get('consent') is True)
    return False
class H(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def sendj(self,code,obj,cookie=None):
        b=json.dumps(obj).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(b)))
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers();self.wfile.write(b)
    def body(self):
        n=int(self.headers.get('Content-Length','0'));
        if n<0:raise ValueError('Invalid length') 
        if n>(6*1024*1024 if urlparse(self.path).path=='/api/media-upload' else 65536):raise ValueError('Request too large')
        d=json.loads(self.rfile.read(n) or b'{}')
        if not isinstance(d,dict):raise ValueError('Object required')
        return d
    def user(self,c):
        t=next((x.strip()[3:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('tf=')),'')
        return one(c,'select a.* from accounts a join sessions s on a.id=s.account_id where s.token=? and s.expires>?',(tokenhash(t),int(time.time()))) if t else None
    def do_GET(self):self.route('GET')
    def do_POST(self):self.route('POST')
    def route(self,method):
        path=urlparse(self.path).path
        if method=='GET' and path in {'/','/app.js','/style.css','/manifest.webmanifest','/icon.svg','/sw.js','/offline-demo.html'}:
            f=ROOT/('index.html' if path=='/' else path[1:]);b=f.read_bytes();self.send_response(200);self.send_header('Content-Type',{'html':'text/html; charset=utf-8','js':'text/javascript','css':'text/css','webmanifest':'application/manifest+json','svg':'image/svg+xml'}[f.suffix[1:]]);self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Cache-Control','no-cache');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
        try:
            if method=='POST':
                origin=self.headers.get('Origin');expected=os.getenv('TF_ORIGIN','http://'+self.headers.get('Host',''))
                if origin!=expected:return self.sendj(403,{'error':'Origin rejected'})
                d=self.body()
            else:d={}
            with conn() as c:
                if path=='/api/register' and method=='POST':
                    if not rate_ok(('register',self.client_address[0]),c):return self.sendj(429,{'error':'Try again later'})
                    create_account(c,d['email'],d['password']);return self.sendj(200,{'message':'Awaiting approval'})
                if path=='/api/login' and method=='POST':
                    email=d['email'].strip().lower()
                    if not rate_ok(('login',self.client_address[0],email),c) or not rate_ok(('login-ip',self.client_address[0]),c):return self.sendj(429,{'error':'Try again later'})
                    a=one(c,'select * from accounts where email=?',(email,))
                    if not isinstance(d['password'],str) or len(d['password'])>200 or not a or not hmac.compare_digest(a['password'],pw(d['password'],a['salt'])):return self.sendj(401,{'error':'Invalid credentials'})
                    if a['role']=='admin' and not verify_mfa(c,a,d.get('otp')):return self.sendj(401,{'error':'Authenticator or recovery code required or invalid'})
                    q(c,'delete from sessions where expires<=?',(int(time.time()),));t=secrets.token_urlsafe(32);q(c,'insert into sessions values(?,?,?)',(tokenhash(t),a['id'],int(time.time())+28800));return self.sendj(200,{'message':'Signed in'},'tf='+t+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800'+('; Secure' if os.getenv('TF_ORIGIN','').startswith('https:') else ''))
                u=self.user(c)
                if not u:return self.sendj(401,{'error':'Sign in required'})
                if path=='/api/logout' and method=='POST':
                    t=next((x.strip()[3:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('tf=')),'');q(c,'delete from sessions where token=?',(tokenhash(t),));return self.sendj(200,{},'tf=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if os.getenv('TF_ORIGIN','').startswith('https:') else ''))
                if path=='/api/me' and method=='GET':return self.sendj(200,{k:u[k] for k in ('id','email','role','approved')})
                if not u['approved']:return self.sendj(403,{'error':'Account awaiting approval'})
                if security.required() and u['role']=='admin' and not one(c,'select account_id from admin_mfa where account_id=?',(u['id'],)):return self.sendj(403,{'error':'MFA required'})
                if path.startswith('/api/education/'):
                    code,result=education.route(sys.modules[__name__],c,u,path,method,d);return self.sendj(code,result)
                if path=='/api/mfa' and method=='GET' and u['role']=='admin':return self.sendj(200,{'enabled':bool(one(c,'select account_id from admin_mfa where account_id=?',(u['id'],)))})
                if path=='/api/mfa' and method=='POST' and u['role']=='admin':
                    if not rate_ok(('mfa',u['id']),c):return self.sendj(429,{'error':'Try again later'})
                    if not hmac.compare_digest(u['password'],pw(d['password'],u['salt'])):return self.sendj(403,{'error':'Invalid password'})
                    if one(c,'select account_id from admin_mfa where account_id=?',(u['id'],)):return self.sendj(409,{'error':'MFA already enabled'})
                    secret=d.get('secret','');step=int(time.time())//30
                    if not re.fullmatch('[A-Z2-7]{32}',secret):raise ValueError('Invalid setup key')
                    matched=next((t for t in range(step-1,step+2) if hmac.compare_digest(totp(secret,t),str(d.get('otp','')))),None)
                    if matched is None:return self.sendj(403,{'error':'Invalid authenticator code'})
                    q(c,'insert into admin_mfa values(?,?,?)',(u['id'],security.seal(secret),matched));codes=[secrets.token_hex(16) for _ in range(8)]
                    for code in codes:q(c,'insert into mfa_recovery values(?,?)',(u['id'],tokenhash(code)))
                    q(c,'delete from sessions where account_id=?',(u['id'],));audit(c,u,'MFA enabled',u['id']);return self.sendj(200,{'codes':codes},'tf=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if os.getenv('TF_ORIGIN','').startswith('https:') else ''))
                if path=='/api/password' and method=='POST':
                    if not rate_ok(('password',u['id']),c):return self.sendj(429,{'error':'Try again later'})
                    old,new=d['old'],d['new']
                    if not isinstance(old,str) or len(old)>200 or not hmac.compare_digest(u['password'],pw(old,u['salt'])):return self.sendj(403,{'error':'Invalid current password'})
                    if not isinstance(new,str) or not 12<=len(new)<=200 or old==new:raise ValueError('Choose a different password of 12–200 characters')
                    salt=secrets.token_hex(16);q(c,'update accounts set salt=?,password=? where id=?',(salt,pw(new,salt),u['id']));q(c,'delete from sessions where account_id=?',(u['id'],));audit(c,u,'password changed',u['id']);return self.sendj(200,{},'tf=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'+('; Secure' if os.getenv('TF_ORIGIN','').startswith('https:') else ''))
                accounts={a['id']:a for a in allrows(c,'select id,email,role,approved,mentor from accounts')}
                for r in allrows(c,"select owner,payload from records where kind='profile'"):
                    if r['owner'] in accounts:accounts[r['owner']]['consent']=json.loads(r['payload']).get('consent') is True
                scopes={r['account_id']:r for r in allrows(c,'select * from account_scope')}
                if path=='/api/media' and method=='GET':
                    rows=allrows(c,'select * from media_objects order by created desc')
                    return self.sendj(200,[r for r in rows if r['owner']==u['id'] or (r['kind']=='photo' and u['role']=='mentor' and accounts.get(r['owner'],{}).get('mentor')==u['id'] and accounts[r['owner']]['approved'] and accounts[r['owner']].get('consent'))])
                if path=='/api/media-upload' and method=='POST':
                    if not rate_ok(('media-upload',u['id']),c):return self.sendj(429,{'error':'Upload limit reached'})
                    kind=d.get('kind');title=d.get('title','').strip()
                    if not title or len(title)>120:raise ValueError('Title required (maximum 120 characters)')
                    data,mime=media.prepare(kind,d.get('data'));i=secrets.token_hex(16);store=media.storage()
                    store.put(i,data,mime)
                    try:
                        q(c,'insert into media_objects values(?,?,?,?,?,?,?)',(i,u['id'],kind,title,mime,len(data),int(time.time())));audit(c,u,'media upload',i);c.commit()
                    except Exception:
                        store.delete(i);raise
                    return self.sendj(200,{'id':i})
                if path.startswith('/api/media-file/') and method=='GET':
                    i=path.rsplit('/',1)[1];r=one(c,'select * from media_objects where id=?',(i,))
                    if not r or not (r['owner']==u['id'] or (r['kind']=='photo' and u['role']=='mentor' and accounts.get(r['owner'],{}).get('mentor')==u['id'] and accounts[r['owner']]['approved'] and accounts[r['owner']].get('consent'))):return self.sendj(403,{'error':'Media not authorized'})
                    data=media.storage().get(i)
                    if len(data)!=r['size']:raise ValueError('Unexpected media size')
                    self.send_response(200);self.send_header('Content-Type',r['mime']);self.send_header('Content-Disposition','attachment; filename="media.'+('jpg' if r['kind']=='photo' else 'pdf')+'"');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
                if path=='/api/media-delete' and method=='POST':
                    r=one(c,'select * from media_objects where id=?',(d['id'],))
                    if not r or r['owner']!=u['id']:return self.sendj(403,{'error':'Media not authorized'})
                    media.storage().delete(r['id']);q(c,'delete from media_objects where id=?',(r['id'],));audit(c,u,'media delete',r['id']);return self.sendj(200,{})
                if path=='/api/scope' and method=='POST' and u['role']=='admin':
                    target=d['id']; values=[str(d.get(k,'')).strip().lower() for k in ('country','region','congregation')]
                    if target not in accounts or not values[0] or any(len(v)>100 for v in values) or (values[2] and not values[1]):raise ValueError('Invalid scope')
                    q(c,'insert into account_scope values(?,?,?,?,?) on conflict(account_id) do update set country=excluded.country,region=excluded.region,congregation=excluded.congregation,consent=excluded.consent',(target,*values,0));audit(c,u,'scope changed',target);return self.sendj(200,{})
                if path=='/api/scope-consent' and method=='POST':
                    if type(d.get('consent')) is not bool:raise ValueError('Boolean required')
                    q(c,'update account_scope set consent=? where account_id=?',(int(d['consent']),u['id']));return self.sendj(200,{})
                if path=='/api/scope' and method=='GET':return self.sendj(200,list(scopes.values()) if u['role']=='admin' else [scopes[u['id']]] if u['id'] in scopes else [])
                if path=='/api/regional-report' and method=='GET' and u['role'] in {'admin','coordinator'}:
                    own=scopes.get(u['id']);rows=[]
                    for aid,scope in scopes.items():
                        if not accounts[aid]['approved'] or not scope['consent'] or accounts[aid]['role']!='devotee':continue
                        if u['role']=='coordinator' and (not own or not own['country'] or any(own[k] and own[k]!=scope[k] for k in ('country','region','congregation'))):continue
                        rows.append({'country':scope['country'],'region':scope['region'],'congregation':scope['congregation'],'assigned':bool(accounts[aid]['mentor'])})
                    return self.sendj(200,{'total':len(rows),'assigned':sum(r['assigned'] for r in rows),'unassigned':sum(not r['assigned'] for r in rows)})
                if path=='/api/accounts' and method=='GET':
                    visible=[a for a in accounts.values() if u['role']=='admin' or a['id']==u['id'] or u['role']=='mentor' and a['mentor']==u['id'] and a['approved']==1 and a.get('consent')];return self.sendj(200,visible)
                if path=='/api/accounts' and method=='POST' and u['role']=='admin':
                    a=accounts.get(d['id']);role=d['role'];mentor=d.get('mentor','');approved=int(d['approved'])
                    if not a or role not in ROLES or approved not in (0,1) or d['id']==u['id'] or (mentor and (mentor==d['id'] or accounts.get(mentor,{}).get('role')!='mentor' or not accounts[mentor]['approved'])):raise ValueError('Invalid account change')
                    if security.required() and role=='admin' and a['role']!='admin':return self.sendj(403,{'error':'Admin promotion requires controlled MFA enrollment'})
                    q(c,'update accounts set role=?,approved=?,mentor=? where id=?',(role,approved,mentor,d['id']));
                    if role!='mentor' or not approved:q(c,"update accounts set mentor='' where mentor=?",(d['id'],))
                    if not approved or role!=a['role']:q(c,'delete from sessions where account_id=?',(d['id'],))
                    if mentor!=a['mentor']:q(c,'insert into mentor_history values(?,?,?,?,?,?)',(secrets.token_hex(16),a['id'],a['mentor'],mentor,u['id'],int(time.time())))
                    audit(c,u,'account change',d['id']);return self.sendj(200,{})
                if path=='/api/mentor-history' and method=='GET':
                    rows=allrows(c,'select * from mentor_history order by stamp desc') if u['role']=='admin' else allrows(c,'select * from mentor_history where subject=? order by stamp desc',(u['id'],))
                    return self.sendj(200,rows)
                if path=='/api/learning-progress' and method=='POST':
                    r=one(c,'select * from records where id=?',(d['id'],))
                    if not r or r['kind']!='learning' or r['subject']!=u['id']:return self.sendj(403,{'error':'Assignment not authorized'})
                    if type(d.get('completed')) is not bool:raise ValueError('Completion must be boolean')
                    q(c,'insert into learning_progress values(?,?,?,?) on conflict(record_id) do update set completed=excluded.completed,updated=excluded.updated',(r['id'],u['id'],int(d['completed']),int(time.time())))
                    audit(c,u,'learning progress',r['id']);return self.sendj(200,{})
                if path=='/api/records' and method=='GET':
                    rows=[{**r,'payload':json.loads(r['payload'])} for r in allrows(c,'select * from records order by updated desc') if allowed(u,r,accounts)]
                    progress={p['record_id']:p for p in allrows(c,'select * from learning_progress')}
                    for r in rows:
                        if r['kind']=='learning':r['completion']=bool(progress.get(r['id'],{}).get('completed',0))
                    return self.sendj(200,rows)
                if path=='/api/records' and method=='POST':
                    kind=d['kind'];payload=d['payload'];i=d.get('id') or secrets.token_hex(16);subject=d.get('subject') or u['id'];old=one(c,'select * from records where id=?',(i,))
                    if not isinstance(i,str) or not re.fullmatch('[0-9a-f]{32}',i):raise ValueError('Invalid record ID')
                    if kind not in KINDS or not isinstance(payload,dict) or not isinstance(payload.get('title'),str) or not payload['title'].strip() or len(json.dumps(payload))>20000:raise ValueError('Invalid record')
                    if kind=='profile':
                        subject=u['id']; existing=one(c,"select * from records where kind='profile' and owner=?",(u['id'],));
                        if existing and (not old or old['id']!=existing['id']):raise ValueError('Edit your existing profile')
                    if subject!=u['id'] and not (kind in CARE and u['role']=='mentor' and accounts.get(subject,{}).get('mentor')==u['id'] and accounts[subject].get('consent') and accounts[subject]['approved']):return self.sendj(403,{'error':'Subject not authorized'})
                    r={'id':i,'kind':kind,'owner':u['id'],'subject':subject,'payload':json.dumps(payload),'updated':int(time.time())}
                    if old:
                        if old['kind']!=kind or old['subject']!=subject or old['owner']!=u['id'] or not allowed(u,old,accounts,True):return self.sendj(403,{'error':'Record not authorized'})
                    if not allowed(u,r,accounts,True):return self.sendj(403,{'error':'Record not authorized'})
                    if old:q(c,'update records set payload=?,updated=? where id=?',(r['payload'],r['updated'],i))
                    else:q(c,'insert into records values(?,?,?,?,?,?)',tuple(r.values()))
                    audit(c,u,'save '+kind,i);return self.sendj(200,{'id':i})
                if path=='/api/delete' and method=='POST':
                    r=one(c,'select * from records where id=?',(d['id'],))
                    if not r or r['owner']!=u['id'] or not allowed(u,r,accounts,True):return self.sendj(403,{'error':'Record not authorized'})
                    q(c,'delete from learning_progress where record_id=?',(r['id'],));q(c,'delete from records where id=?',(r['id'],));audit(c,u,'delete '+r['kind'],r['id']);return self.sendj(200,{})
                if path=='/api/audit' and method=='GET' and u['role']=='admin':return self.sendj(200,allrows(c,'select * from audit order by stamp desc limit 200'))
                return self.sendj(403,{'error':'Not authorized'})
        except (ValueError,KeyError,TypeError) as e:self.sendj(400,{'error':'Invalid request: '+str(e)[:200]})
        except Exception:self.sendj(500,{'error':'Server error'})
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--init-admin',action='store_true');p.add_argument('--port',type=int,default=8080);a=p.parse_args();init()
    if a.init_admin:
        import getpass
        with conn() as c:create_account(c,input('Admin email: '),getpass.getpass('Password: '),'admin',1)
    else:
        security.enforce_startup(sys.modules[__name__]);ThreadingHTTPServer((os.getenv('TF_BIND','127.0.0.1'),a.port),H).serve_forever()
