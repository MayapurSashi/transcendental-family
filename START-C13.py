import os, sys, subprocess, getpass
from pathlib import Path
root=Path(__file__).resolve().parent
key=Path.home()/'tf-beta-mfa.key'
if not key.is_file():
    sys.exit('Missing existing MFA key. Securely copy tf-beta-mfa.key from your original Windows user home folder to '+str(key)+'. Do not generate a replacement.')
from cryptography.fernet import Fernet
try:
    os.environ['TF_MFA_KEY']=key.read_text().strip()
    Fernet(os.environ['TF_MFA_KEY'].encode())
except Exception:
    sys.exit('Invalid MFA key file format.')
os.environ['TF_REQUIRE_ADMIN_MFA']='1'
for name,label,secret in [('DATABASE_URL','Neon beta-testing database connection string',True),('TF_S3_ENDPOINT','S3 endpoint URL',False),('TF_S3_BUCKET','Private bucket name',False),('TF_S3_REGION','S3 region',False),('TF_S3_ACCESS_KEY_ID','S3 access key ID',True),('TF_S3_SECRET_ACCESS_KEY','S3 secret access key',True)]:
    value=(getpass.getpass if secret else input)(label+': ').strip()
    if not value: sys.exit('Missing required setting: '+name)
    os.environ[name]=value
os.environ['TF_MEDIA_MODE']='s3'
if subprocess.run([sys.executable,'cloud_verify.py','--live'],cwd=root).returncode:
    sys.exit('Cloud verification failed; server not started.')
sys.exit(subprocess.run([sys.executable,'server.py'],cwd=root).returncode)
