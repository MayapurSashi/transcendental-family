"""MFA secret encryption; keep key outside database and backups."""
import os,re
from cryptography.fernet import Fernet
PREFIX='enc:v1:'
def cipher():
    key=os.getenv('TF_MFA_KEY','')
    if not key: raise RuntimeError('TF_MFA_KEY required')
    return Fernet(key.encode())
def required(): return os.getenv('TF_REQUIRE_ADMIN_MFA')=='1'
def seal(secret):
    if not os.getenv('TF_MFA_KEY') and not required(): return secret
    return PREFIX+cipher().encrypt(secret.encode()).decode()
def unseal(value):
    if value.startswith(PREFIX): return cipher().decrypt(value[len(PREFIX):].encode()).decode()
    if required(): raise RuntimeError('Unencrypted MFA secret')
    return value
def migrate(s):
    cipher()
    with s.conn() as c:
        for row in s.allrows(c,'select account_id,secret from admin_mfa'):
            if row['secret'].startswith(PREFIX): unseal(row['secret']);continue
            if not re.fullmatch('[A-Z2-7]{32}',row['secret']):raise RuntimeError('Invalid stored MFA secret')
            s.q(c,'update admin_mfa set secret=? where account_id=?',(seal(row['secret']),row['account_id']))
        s.q(c,'delete from sessions')
def enforce_startup(s):
    if not required(): return
    cipher()
    with s.conn() as c:
        rows=s.allrows(c,"select a.id,m.secret from accounts a left join admin_mfa m on a.id=m.account_id where a.role='admin' and a.approved=1")
        if not rows:raise RuntimeError('Enroll an approved administrator before enforcing MFA')
        for row in rows:
            if not row['secret']:raise RuntimeError('Approved administrator lacks MFA')
            unseal(row['secret'])
        s.q(c,"delete from sessions where account_id in (select id from accounts where role='admin')")
