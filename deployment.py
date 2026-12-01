"""WSGI adapter for the existing HTTP routes. Staging only until security review."""
import io, os, re, json
from http import HTTPStatus
from urllib.parse import urlsplit
import server

MAX_BODY=6*1024*1024

def validate():
    origin=os.environ.get('TF_ORIGIN','')
    u=urlsplit(origin)
    if not server.URL or urlsplit(server.URL).scheme not in ('postgres','postgresql'):
        raise RuntimeError('A PostgreSQL DATABASE_URL is required')
    if u.scheme!='https' or not u.hostname or u.path or u.query or u.fragment or u.username or u.password:
        raise RuntimeError('Set TF_ORIGIN to the exact HTTPS public origin, without trailing slash')
    if os.getenv('TF_DEPLOYMENT_ACK')!='fictional-data-only':
        raise RuntimeError('Staging acknowledgement required')
    if os.getenv('TF_MEDIA_MODE','disabled') not in ('disabled','s3'):
        raise RuntimeError('Local media storage is not supported on ephemeral cloud disks')

class Request(server.H):
    def __init__(self,environ):
        self.path=environ.get('PATH_INFO','/')
        self.headers={k[5:].replace('_','-').title():v for k,v in environ.items() if k.startswith('HTTP_')}
        self.headers['Content-Length']=environ.get('CONTENT_LENGTH') or '0'
        self.headers['Content-Type']=environ.get('CONTENT_TYPE','')
        self.client_address=(environ.get('REMOTE_ADDR','unknown'),0)
        self.rfile=environ['wsgi.input'];self.wfile=io.BytesIO();self.response_headers=[];self.code=500
    def send_response(self,code,*args):self.code=code;self.response_headers=[];self.wfile=io.BytesIO()
    def send_header(self,k,v):self.response_headers.append((k,v))
    def end_headers(self):pass

def application(environ,start_response):
    method=environ.get('REQUEST_METHOD','GET');path=environ.get('PATH_INFO','/')
    def finish(code,body,headers=()):
        extra={'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Cache-Control':'no-store','Strict-Transport-Security':'max-age=31536000','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"}
        h=[(k,v) for k,v in headers if k.lower() not in {x.lower() for x in extra}|{'content-length'}];h.extend(extra.items());h.append(('Content-Length',str(len(body))))
        start_response(f'{code} {HTTPStatus(code).phrase}',h);return [body]
    def error(code):return finish(code,json.dumps({'status':HTTPStatus(code).phrase}).encode(),[('Content-Type','application/json')])
    if method not in ('GET','POST'):return error(405)
    try:n=int(environ.get('CONTENT_LENGTH') or 0)
    except ValueError:return error(400)
    if n<0:return error(400)
    if n>MAX_BODY:return error(413)
    if path=='/offline-demo.html':return error(404)
    if path=='/healthz' and method=='GET':
        try:
            with server.conn() as c:server.q(c,'select 1').fetchone()
        except Exception:return error(503)
        return finish(200,b'{"status":"ok"}',[('Content-Type','application/json')])
    req=Request(environ);req.route(method)
    return finish(req.code,req.wfile.getvalue(),req.response_headers)

def create_app():
    validate();server.init();server.security.enforce_startup(server);return application
