TRANSCENDENTAL FAMILY — Beta 1 development candidate

Windows local start (Python 3.10+): extract ZIP, open PowerShell in folder.
  py server.py --init-admin
  py server.py
Open http://127.0.0.1:8080 in Edge or Chrome. Use fictional account records only.
For local verification: py test_beta.py
The app uses local.db (SQLite) by default. Do not share or upload this file.

NEON DEVELOPMENT CONNECTION (not deployed or verified):
  py -m pip install -r requirements.txt
  $env:DATABASE_URL = '<Neon PostgreSQL connection string with sslmode=require>'
  py server.py --init-admin
  py server.py
The generic schema is initialized by the server; use a dedicated empty development database.
The connection string is server-side only; never add it to browser code. The app uses its own
password and session authentication, not Neon Auth. Existing Alpha data is not automatically migrated.

Mobile: responsive web app with manifest and offline connection notice; not a native Flutter APK.
Earlier detailed Alpha 0.5 screens are retained in offline-demo.html, separate local-only records.
Supabase fallback is included as an unchanged ZIP. Centralized modules use a simpler record editor;
advanced workflows, detailed imports/exports, regional scope and course completion are not equivalent
to the earlier prototype. Shared resources can be created by approved mentors/coordinators/admins.
Private journals are never cached by the service worker. No actual archive content is bundled.

PRODUCTION BLOCKERS: HTTPS reverse proxy, rate limits, email verification/recovery, MFA for admins,
least-privilege PostgreSQL service account and DB policy defense-in-depth, protected media storage,
independent encrypted backups and restore drills, regional role rules, consent/retention review,
full migration, audit hardening, penetration testing, live Neon integration tests and load testing.
Do not expose this development HTTP server to the internet. TF_ORIGIN must be configured for any
HTTPS reverse proxy; this does not by itself make the server production ready. No billing configured.

BETA 1.1 — SECURITY HARDENING
Install dependencies with py -m pip install -r requirements.txt before running backup tools.
Password change is available on the dashboard; it invalidates all existing sessions.
Suspending accounts or changing roles invalidates their sessions. Removing mentor eligibility clears assignments.
Development rate limiter is in memory, eight attempts per 15 minutes per IP and account for login;
shared IPs may hit this limit, and restarts reset it. A production distributed limiter is still required.
Local encrypted SQLite backup (AES-GCM, scrypt):
  py backup.py backup local.db local-backup.enc
  py backup.py restore local-backup.enc restored.db
Restore to a NEW filename only. Stop the app before switching databases. Keep the passphrase separate.
The restore tool removes sessions. The active database and temporary snapshots are NOT encrypted by this tool;
use encrypted disk storage, restrict filesystem permissions, and copy encrypted backups off-device.
Neon backups require separate PostgreSQL tooling and have not been implemented or tested here.
No regional data scope, MFA, protected photos, email verification/recovery or live Neon testing yet.
Do not deploy this server publicly or enter real devotee data. 20 local automated regression checks passed.
