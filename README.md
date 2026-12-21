# DIGITAL STUDIO — Starter Build

## Requirements
- Python 3.10+
- No third-party Python packages required.

## Run on Windows
1. Install Python 3.10 or newer.
2. Double-click `run_windows.bat`.
3. Open `http://127.0.0.1:8000`.
4. Open `http://127.0.0.1:8000/admin.html` to create the first admin account.

## Run manually
```bash
python app.py
```

## Included
- Responsive Arabic-first landing page with an English language toggle.
- Services, process, clearly-labelled concept portfolio, package inquiry cards.
- Project request form connected to SQLite.
- Contact message endpoint.
- Initial administrator setup, password hashing, signed HttpOnly session cookie.
- Admin dashboard with project-request list, status updates, contact-message inbox, and summary counters.
- SQLite database created automatically in `data/company.db`.

## Important status
This is a first runnable foundation, not a finished production platform. Projects, tasks, customer CRM, editable CMS, role management, file uploads, email delivery, advanced audit views, full bilingual content management and production deployment are not implemented yet. The admin dashboard currently manages incoming requests and views contact messages; it is not yet a complete CRM.

Before public launch:
- Deploy behind HTTPS and a production-grade reverse proxy.
- Set secure cookie flags for HTTPS and configure trusted origins / CSRF protections for every state-changing endpoint.
- Add robust persistent rate limiting, account lockout, session revocation and security headers (including a tested CSP).
- Add admin user management and server-enforced granular role permissions.
- Review privacy/terms and retention requirements.
- Add backups and test restore procedures.
- Run dependency, code, penetration and accessibility reviews.
- Configure real company name, logo, contact details, package prices and domain.

The development server binds to 127.0.0.1 by default and is not intended to be exposed directly to the public internet.


## Updating an existing local installation
The `data/` folder is intentionally not included in this source archive because it contains private local data. When updating an existing installation, keep the existing `data/` folder (especially `company.db` and `.secret`) and replace only the application files. Back up the entire project folder before updating. If installing into a new folder, copy the old `data/` folder into it before the first run.


## Public deployment
See `DEPLOY_GUIDE_AR.md` and `wsgi.py`. The local `app.py` remains available for Windows development. The WSGI deployment uses `deploy_app.py` and Flask. The archive intentionally excludes `data/`; transfer the private `data` directory directly into your private hosting account if preserving existing admin credentials and requests.


## النشر على Render مع Neon
للنشر باستخدام PostgreSQL، راجع `DEPLOY_GUIDE_AR.md`. عند ضبط `DATABASE_URL` في بيئة الاستضافة يستخدم التطبيق Neon تلقائيًا، وعند عدم ضبطه يستمر التشغيل المحلي باستخدام SQLite. لا تضع رابط قاعدة البيانات أو كلمة المرور في ملفات المشروع أو GitHub.
