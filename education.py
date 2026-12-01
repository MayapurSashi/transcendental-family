from urllib.parse import urlsplit
import secrets,json,time
CATEGORIES={'TFTD','Q&A','Weekly Lessons','Bhagavad Gita','Lecture','Other'}
def resource(d):
    if not isinstance(d,dict):raise ValueError('Resource must be an object')
    out={}
    for k,limit in [('title',300),('category',30),('language',60),('source',500),('url',1000),('text',12000)]:
        v=d.get(k,'')
        if not isinstance(v,str) or len(v)>limit:raise ValueError('Invalid '+k)
        out[k]=v.strip()
    if not out['title'] or not out['source'] or out['category'] not in CATEGORIES or not (out['text'] or out['url']):raise ValueError('Title, category, source and text or URL required')
    if out['url']:
        u=urlsplit(out['url'])
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('Use HTTPS resource links')
    return out

def route(s,c,u,path,method,d):
    q,one,rows=s.q,s.one,s.allrows
    uid=u['id'];admin=u['role']=='admin'
    if path=='/api/education/library' and method=='GET':return 200,[{**r,'content':json.loads(r['content'])} for r in rows(c,'select * from edu_resources order by title,id')]
    if path=='/api/education/import' and method=='POST':
        if not admin:return 403,{'error':'Administrator required'}
        batch=d.get('resources')
        if not isinstance(batch,list) or not 1<=len(batch)<=50:raise ValueError('Import 1–50 resources per batch')
        clean=[resource(x) for x in batch];n=0
        for x in clean:
            canonical=json.dumps(x,sort_keys=True,ensure_ascii=False);key=s.hashlib.sha256(canonical.encode()).hexdigest()
            n+=q(c,'insert into edu_resources values(?,?,?,?,?) on conflict(digest) do nothing',(secrets.token_hex(16),x['title'],canonical,key,uid)).rowcount
        s.audit(c,u,'education import',str(n));return 200,{'imported':n,'duplicates':len(clean)-n}
    if path=='/api/education/courses' and method=='GET':
        result=rows(c,'select * from edu_courses order by title'); progress=rows(c,'select course_id,resource_id from edu_progress where account_id=?',(uid,));enrolled={r['course_id'] for r in rows(c,'select course_id from edu_enrolments where account_id=?',(uid,))}
        for r in result:r['lessons']=json.loads(r['lessons']);r['enrolled']=r['id'] in enrolled;r['completed']=[p['resource_id'] for p in progress if p['course_id']==r['id']]
        return 200,result
    if path=='/api/education/courses' and method=='POST':
        if not admin:return 403,{'error':'Administrator required'}
        title=d.get('title');lessons=d.get('lessons')
        if not isinstance(title,str) or not title.strip() or len(title)>300 or not isinstance(lessons,list) or not 1<=len(lessons)<=50 or any(not isinstance(x,str) for x in lessons) or len(set(lessons))!=len(lessons):raise ValueError('Valid title and 1–50 distinct lessons required')
        if any(not one(c,'select id from edu_resources where id=?',(x,)) for x in lessons):raise ValueError('Unknown resource')
        i=secrets.token_hex(16);q(c,'insert into edu_courses values(?,?,?,?)',(i,title.strip(),json.dumps(lessons),uid));s.audit(c,u,'education course',i);return 200,{'id':i}
    if path=='/api/education/enrol' and method=='POST':
        i=d['course_id'];
        if not one(c,'select id from edu_courses where id=?',(i,)):raise ValueError('Unknown course')
        q(c,'insert into edu_enrolments values(?,?,?) on conflict(account_id,course_id) do nothing',(uid,i,int(time.time())));return 200,{}
    if path=='/api/education/progress' and method=='POST':
        i,r=d['course_id'],d['resource_id'];course=one(c,'select * from edu_courses where id=?',(i,))
        if not course or not one(c,'select course_id from edu_enrolments where account_id=? and course_id=?',(uid,i)):return 403,{'error':'Enrol first'}
        if r not in json.loads(course['lessons']) or type(d.get('completed')) is not bool:raise ValueError('Invalid lesson or completion')
        if d['completed']:q(c,'insert into edu_progress values(?,?,?) on conflict(account_id,course_id,resource_id) do nothing',(uid,i,r))
        else:q(c,'delete from edu_progress where account_id=? and course_id=? and resource_id=?',(uid,i,r))
        return 200,{}
    return 404,{'error':'Unknown education endpoint'}
