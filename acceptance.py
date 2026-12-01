"""Repeatable acceptance runner. Child tests cannot inherit cloud configuration."""
import os,subprocess,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def main():
 env={k:v for k,v in os.environ.items() if not k.startswith('TF_') and k!='DATABASE_URL'}
 node=shutil.which('node')
 if not node:print('FAIL: Node.js not found');return 1
 tasks=[(node,'--check','app.js'),(node,'--check','sw.js'),(sys.executable,'-m','py_compile',*sorted(p.name for p in ROOT.glob('*.py')))]+[(sys.executable,f) for f in ('test_beta.py','test_13.py','test_14.py','test_15.py','test_cloud.py','test_deployment.py','test_security.py','test_acceptance.py')]
 for args in tasks:
  print('RUN', ' '.join(args),flush=True)
  if subprocess.run(args,cwd=ROOT,env=env).returncode:return 1
 print('PASS: local build and regression suite. No live cloud, mobile or production certification.',flush=True);return 0
if __name__=='__main__':sys.exit(main())
