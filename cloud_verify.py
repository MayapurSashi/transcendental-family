"""Explicit, non-secret cloud readiness probe. No automatic provisioning."""
import os, secrets, argparse, json

def check_database():
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=15) as c:
        assert c.execute('select 1').fetchone()==(1,)
        c.execute('create temporary table tf_probe (value text) on commit drop')
        token=secrets.token_hex(16)
        c.execute('insert into tf_probe values (%s)',(token,))
        assert c.execute('select value from tf_probe').fetchone()==(token,)
        c.rollback()

def check_storage():
    import media
    if os.getenv('TF_MEDIA_MODE')!='s3':raise ValueError('S3 mode required')
    store=media.storage(); key=secrets.token_hex(16); payload=b'Transcendental Family synthetic probe'
    try:
        store.put(key,payload,'application/octet-stream')
        if store.get(key)!=payload:raise RuntimeError('Readback mismatch')
    finally:store.delete(key)
    try:store.get(key)
    except store.client.exceptions.ClientError as exc:
        if str(exc.response.get('Error',{}).get('Code')) not in {'NoSuchKey','404','NotFound'}:raise
    else:raise RuntimeError('Deleted object still exists')

def inventory():
    return {k:bool(os.getenv(k)) for k in ('DATABASE_URL','TF_MEDIA_MODE','TF_S3_ENDPOINT','TF_S3_BUCKET','TF_S3_REGION','TF_S3_ACCESS_KEY_ID','TF_S3_SECRET_ACCESS_KEY')}

def main():
    p=argparse.ArgumentParser();p.add_argument('--live',action='store_true');a=p.parse_args()
    print(json.dumps(inventory(),indent=2))
    if not a.live:return
    failed=False
    for name,fn in [('PostgreSQL',check_database),('Object storage',check_storage)]:
        try:fn();print('PASS',name)
        except Exception as e:failed=True;print('FAIL',name,type(e).__name__,'(details suppressed to protect credentials)')
    for name in ('Neon Auth','AI Gateway','Functions','Realtime'):print('NOT INTEGRATED',name)
    raise SystemExit(1 if failed else 0)
if __name__=='__main__':main()
