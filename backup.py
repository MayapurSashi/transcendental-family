"""Encrypted local SQLite backup and restore; stop application before restore."""
import argparse, getpass, os, sqlite3, tempfile
from pathlib import Path
from contextlib import closing
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
MAGIC=b'TFbackup1'
def key(password,salt):return Scrypt(salt=salt,length=32,n=2**15,r=8,p=1).derive(password.encode())
def backup(source,dest,password):
    source,dest=Path(source),Path(dest)
    if not source.is_file() or dest.exists():raise ValueError('Source missing or destination already exists')
    with tempfile.TemporaryDirectory() as d:
        snapshot=Path(d)/'snapshot.db'
        with closing(sqlite3.connect(str(source))) as a, closing(sqlite3.connect(str(snapshot))) as b:a.backup(b)
        salt,nonce=os.urandom(16),os.urandom(12)
        blob=MAGIC+salt+nonce+AESGCM(key(password,salt)).encrypt(nonce,snapshot.read_bytes(),MAGIC)
        with dest.open('xb') as f:f.write(blob)
def restore(source,dest,password):
    dest=Path(dest)
    if dest.exists() or Path(str(dest)+'-wal').exists() or Path(str(dest)+'-shm').exists():raise ValueError('Restore only into a new filename')
    data=Path(source).read_bytes();n=len(MAGIC)
    if data[:n]!=MAGIC:raise ValueError('Invalid backup format')
    plain=AESGCM(key(password,data[n:n+16])).decrypt(data[n+16:n+28],data[n+28:],MAGIC)
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)/'restore.db';tmp.write_bytes(plain)
        with closing(sqlite3.connect(str(tmp))) as c:
            if c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('Database integrity failure')
            c.execute('delete from sessions');c.commit()
        with dest.open('xb') as f:f.write(tmp.read_bytes())
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['backup','restore']);p.add_argument('source');p.add_argument('destination');a=p.parse_args();password=getpass.getpass('Backup passphrase: ')
    if len(password)<16:raise SystemExit('Use at least 16 characters')
    if a.action=='backup' and password!=getpass.getpass('Confirm passphrase: '):raise SystemExit('Passphrases differ')
    (backup if a.action=='backup' else restore)(a.source,a.destination,password)
    print('Completed. Keep the passphrase separately from the backup.')
