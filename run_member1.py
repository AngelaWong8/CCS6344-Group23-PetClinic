"""PawCare Member 1 launcher. See MEMBER1.md for setup and checks."""

import argparse
import secrets
import subprocess
import sys
from getpass import getpass

import pyodbc
from waitress import serve

from app import db
from app.security import credentials
from app.web import create_app


def check_pages():
    def no_db():
        raise RuntimeError("The login page should not require SQL for an anonymous GET.")

    app = create_app(no_db, secrets.token_hex(32))
    app.testing = True
    with app.test_client() as client:
        for path in ("/login", "/register", "/member1/static/clinic.css"):
            res = client.get(path)
            res.close()
            if res.status_code != 200:
                raise ValueError("Cannot load " + path + ". Check app/templates/member1 and app/static.")
    print("Login, registration and CSS: OK")


def setup(settings):
    if db.has_credentials(settings):
        raise ValueError("Existing SQL credentials in .env. Use check-app to verify them.")
    if db.LOCAL.exists():
        raise ValueError("pawcare-local.env already exists. Run python run_member1.py serve.")
    if (
        subprocess.run(
            ["git", "check-ignore", "-q", "--", db.LOCAL.name], cwd=db.ROOT, check=False
        ).returncode != 0
    ):
        raise ValueError("Before setup, add pawcare-local.env to the project .gitignore.")
    check_pages()
    with db.transaction(lambda: db.connect(settings, windows=True)) as cur:
        if (
            cur.execute(
                "SELECT CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int)"
            ).fetchone()[0]
            != 0
        ):
            raise ValueError("Mixed Mode is needed for a separate SQL login.")
        print("Local target:", settings["DB_SERVER"], db.counts(cur))
    print(
        "Creates one SQL login and matching database user with limited permissions on"
    )
    print("dbo.Users and dbo.Owners. Saves generated credentials in pawcare-local.env.")
    if input("Type CREATE to proceed: ").strip() != "CREATE":
        return
    # DDL literals use only generated, restricted ASCII values, never submitted form data.
    name = "PawCareM1_" + secrets.token_hex(5)
    password = "Aa9!" + secrets.token_urlsafe(32)
    values = {
        "DB_SERVER": settings["DB_SERVER"],
        "DB_NAME": settings["DB_NAME"],
        "DB_USER": name,
        "DB_PASSWORD": password,
        "FLASK_SECRET_KEY": secrets.token_hex(32),
    }
    created = False
    try:
        with db.transaction(lambda: db.connect(settings, windows=True)) as cur:
            cur.execute(
                f"CREATE LOGIN [{name}] WITH PASSWORD = '{password}', CHECK_POLICY = ON, DEFAULT_DATABASE = [PetClinicDB]"
            )
            cur.execute(f"CREATE USER [{name}] FOR LOGIN [{name}]")
            cur.execute(f"GRANT SELECT, INSERT ON OBJECT::dbo.Users TO [{name}]")
            cur.execute(
                f"GRANT UPDATE ON OBJECT::dbo.Users (LastLogin, AccountStatus, Role) TO [{name}]"
            )
            cur.execute(f"GRANT SELECT, INSERT ON OBJECT::dbo.Owners TO [{name}]")
            cur.execute(
                f"GRANT UPDATE ON OBJECT::dbo.Owners (PhoneNo, Email, HomeAddress) TO [{name}]"
            )
            with db.LOCAL.open("x", encoding="utf-8") as out:
                created = True
                for k, v in values.items():
                    out.write(f"{k}={v}\n")
    except Exception:
        if created:
            db.LOCAL.unlink(missing_ok=True)
        raise
    print("Created", name, "and pawcare-local.env. Keep this file private.")
    check_app(db.app_config(settings))


def check_app(settings):
    with db.transaction(lambda: db.connect(settings)) as cur:
        if tuple(
            cur.execute(
                "SELECT IS_SRVROLEMEMBER('sysadmin'), IS_MEMBER('db_owner')"
            ).fetchone()
        ) != (0, 0):
            raise ValueError("Use a non-administrator SQL login for Flask.")
        print("App connection OK (database, users, owners):", db.counts(cur))


def create_admin(settings):
    # Interactive, local DBA command only. Never changes an existing account.
    with db.transaction(lambda: db.connect(settings, windows=True)) as cur:
        if cur.execute("SELECT IS_SRVROLEMEMBER('sysadmin')").fetchone()[0] != 1:
            raise ValueError("This command is for your local SQL administrator only.")
        name = input("NEW local test administrator username: ").strip()
        pwd = getpass("New passphrase (15-128 characters): ")
        if pwd != getpass("Confirm passphrase: "):
            raise ValueError("Passphrases differ.")
        digest, salt = credentials(name, pwd)
        db.add_user(cur, name, digest, salt, "Administrator")
    print("New application administrator created.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("check", "check-app", "setup", "create-admin", "serve"))
    args = p.parse_args()
    settings = db.config()
    if args.command == "check":
        check_pages()
        with db.transaction(lambda: db.connect(settings, windows=True)) as cur:
            print("Windows connection OK (database, users, owners):", db.counts(cur))
            print(
                "Instance and edition:",
                tuple(
                    cur.execute(
                        "SELECT CAST(SERVERPROPERTY('InstanceName') AS nvarchar(128)), CAST(SERVERPROPERTY('Edition') AS nvarchar(128))"
                    ).fetchone()
                ),
            )
    elif args.command == "setup":
        setup(settings)
    elif args.command == "create-admin":
        create_admin(settings)
    else:
        settings = db.app_config(settings)
        if not db.has_credentials(settings):
            raise ValueError("Provide SQL credentials in .env or run setup.")
        if len(settings.get("FLASK_SECRET_KEY", "")) < 32:
            raise ValueError(
                "Set FLASK_SECRET_KEY to a random private key of at least 32 characters."
            )
        check_app(settings)
        if args.command == "check-app":
            return
        application = create_app(
            lambda: db.connect(settings), settings["FLASK_SECRET_KEY"]
        )
        print("Open http://127.0.0.1:5000 in the VM. Stop with Ctrl+C.")
        serve(application, host="127.0.0.1", port=5000, threads=4)


if __name__ == "__main__":
    try:
        main()
    except pyodbc.Error as exc:
        print(
            "SQL error",
            exc.args[0],
            {
                "28000": "Login failed. Check Mixed Mode and the account for this instance.",
                "IM002": "Check DB_DRIVER and your installed ODBC drivers.",
                "42000": "Check the SQL permissions and the two tables.",
                "23000": "Check unique usernames and database constraints.",
                "08001": "Check DB_SERVER, SQL Server service, and TLS certificate settings.",
            }.get(exc.args[0], "Check SQL Server and database access."),
            file=sys.stderr,
        )
        sys.exit(1)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
