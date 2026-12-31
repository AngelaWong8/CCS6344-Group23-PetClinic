# PawCare · Member 1 · Accounts and authentication

Run these commands in PowerShell at the repository root. Each developer uses their own SQL Server instance and private configuration. This module provides registration, sign-in, owner contact details, the reception directory and staff account administration.

## Updating an existing VM

1. Keep your current `.env`, `pawcare-local.env` (if present) and populated database. Stop Waitress with Ctrl+C.
2. Edit the four connection settings in the root `.env` using the table below. Each key should appear once. Keep your working credentials and secret key private.
3. Use the existing virtual environment, install requirements, and run the checks in **Verify and start**. Skip database initialization and `setup` if you already have a working SQL login.

## First-time setup

Use SQL Server 2022 Developer with SSMS, Microsoft ODBC Driver 17 or 18 for SQL Server, Git and 64-bit Python. The Windows project used Python 3.14.11. The ODBC driver is a Windows installation separate from the Python package.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -c "import pyodbc; print(pyodbc.drivers())"
if (!(Test-Path .env)) { Copy-Item .env.example .env }
git check-ignore -v .env pawcare-local.env
```

Both private files should be ignored. Never commit either file. If script activation is unavailable, use `.\venv\Scripts\python.exe` in place of `python` after creating the environment.

In SSMS, connect to your own developer instance using Windows Authentication. **Only on a fresh, empty development database**, run `database/01_create_schema.sql` followed by `database/02_seed_data.sql` from the same revision. The schema script drops existing tables. Do not repeat either script on a populated database.

## Configure the project-root .env

| Key | How to choose the value |
| --- | --- |
| DB_SERVER | Match the SSMS server. Examples include `localhost` for a default instance and `localhost\SQL2022` for a named instance. Use one backslash. |
| DB_NAME | Use `PetClinicDB`. |
| DB_DRIVER | Copy the installed driver name exactly, e.g. `ODBC Driver 18 for SQL Server`. |
| DB_TRUST_CERT | Default `no` verifies the server certificate. Use `yes` only on a trusted, isolated development VM with a self-signed certificate. Both choices use `Encrypt=yes`. |
| DB_USER and DB_PASSWORD | A dedicated SQL login for this instance. Keep placeholders if using automatic setup. |
| FLASK_SECRET_KEY | A private random key with at least 32 characters. Automatic setup can generate one. |

Restart the launcher after edits. All commands read the connection target, driver and certificate policy from the project-root `.env`. An old driver or trust flag in `pawcare-local.env` cannot override them.

Choose one way to supply credentials.

- **Existing or manually provisioned app login.** Set all three secret values in `.env`. To generate a new Flask key locally, use `python -c "import secrets; print(secrets.token_hex(32))"` and keep the output private. Keep an existing key if it already works. Do not use sa, sysadmin or db_owner.
- **Local automatic setup.** Leave the three placeholders unchanged. Use a Windows DBA account and SQL Server Mixed Mode. Run `python run_member1.py check`, then `python run_member1.py setup`. Confirm the displayed instance and type CREATE only if correct. Setup creates a limited SQL login, a mapped database user, and a new ignored `pawcare-local.env`. It will not replace existing credentials. No SQL scripts are run by the launcher.

When both DB_USER and DB_PASSWORD are blank or placeholders, the launcher can use credentials from `pawcare-local.env` for the same DB_SERVER and DB_NAME. If the saved target differs, check the SSMS instance and provide a separate app login for the intended server. Keep the previous credentials private. Avoid mixing partial credentials across files.

The application login needs SELECT and INSERT on dbo.Users and dbo.Owners, UPDATE on Users(LastLogin, AccountStatus, Role), and UPDATE on Owners(PhoneNo, Email, HomeAddress). SQL authentication is used by the website. Windows Authentication is reserved for the explicit CLI commands check, setup and create-admin.

## Verify and start

```powershell
python -m pip install -r requirements.txt
python -m pip check
python run_member1.py check
python run_member1.py check-app
python run_member1.py serve
```

- `check` verifies the login and register pages, CSS, and the Windows database connection. Confirm the reported instance and edition. A fresh seed has six users and two owners. Registered accounts change these numbers.
- `check-app` verifies SQL login access for the website and rejects sysadmin or db_owner membership. If your Windows account has no SQL permissions, a separately provisioned application login can still use check-app and serve.
- Open [PawCare](http://127.0.0.1:5000) inside the VM. Stop with Ctrl+C. This launcher listens on loopback for development.
- Sign in with a team demo account using the separately shared development password. Check that an owner sees their profile, a receptionist can open /owners, and only an administrator can open /admin. A signed-in owner requesting /admin should receive 403.
- Optional for a fresh local test environment only, `python run_member1.py create-admin` creates a new website administrator using the Windows DBA connection. Existing seeded accounts need no reset.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| IM002 or missing driver | Compare DB_DRIVER with the installed Python ODBC driver list. Both driver 17 and driver 18 are supported. |
| 08001 or certificate error | Verify DB_SERVER and the SQL service first. Check the certificate name and issuer. Keep certificate validation enabled outside local development. |
| 28000 or login failed | Confirm Mixed Mode and the app login for this exact instance. A PawCare website username is separate from a SQL login. |
| 42000 or permission denied | Check PetClinicDB, the mapped database user and the grants above. Do not reset the schema. |

## Task 5 integration

The current Flask code uses one application login and application-level role checks. This change only configures connections. Member 2 can initialize the verified application user ID and role on each SQL connection in app/db.py before protected queries. Agree on how anonymous registration and login work before enabling RLS. Test owner isolation, receptionist access, registration and pooled connection reuse. Never accept the acting identity from a form. UserID and OwnerID are different keys.
