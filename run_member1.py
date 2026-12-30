"""Run from the repository root. No schema reset or seed import is performed."""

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

def setup():
    if db.ENV.exists():
        raise ValueError(
            "Existing .env left untouched. See MEMBER1.md for manual configuration."
        )
    if (
        subprocess.run(
            ["git", "check-ignore", "-q", "--", ".env"], cwd=db.ROOT, check=False
        ).returncode
        != 0
    ):
        raise ValueError("Ensure your Git repository ignores .env before setup.")
    with db.transaction(db.connect) as cur:
        if (
            cur.execute(
                "SELECT CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int)"
            ).fetchone()[0]
            != 0
        ):
            raise ValueError("Mixed Mode is needed for a separate SQL login.")
        print("Local target:", db.SERVER, db.counts(cur))
    print(
        "Creates one SQL login and matching database user with limited permissions on"
    )
    print("dbo.Users and dbo.Owners. Saves generated credentials in a NEW local .env.")
    if input("Type CREATE to proceed: ").strip() != "CREATE":
        return
    # DDL literals use only generated, restricted ASCII values, never submitted form data.
    name = "PawCareM1_" + secrets.token_hex(5)
    password = "Aa9!" + secrets.token_urlsafe(32)
    values = {
        "DB_SERVER": db.SERVER,
        "DB_NAME": db.DATABASE,
        "DB_DRIVER": db.DRIVER,
        "DB_USER": name,
        "DB_PASSWORD": password,
        "FLASK_SECRET_KEY": secrets.token_hex(32),
    }
    created = False
    try:
        with db.transaction(db.connect) as cur:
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
            with db.ENV.open("x", encoding="utf-8") as out:
                created = True
                for k, v in values.items():
                    out.write(f"{k}={v}\n")
    except Exception:
        if created:
            db.ENV.unlink(missing_ok=True)
        raise
    print("Created", name, "and .env. Keep .env private.")
    check_app(values)


def check_app(settings):
    with db.transaction(lambda: db.connect(settings)) as cur:
        if tuple(
            cur.execute(
                "SELECT IS_SRVROLEMEMBER('sysadmin'), IS_MEMBER('db_owner')"
            ).fetchone()
        ) != (0, 0):
            raise ValueError("Use a non-administrator SQL login for Flask.")
        print("App connection OK (database, users, owners):", db.counts(cur))


def create_admin():
    # Interactive, local DBA command only. Never changes an existing account.
    with db.transaction(db.connect) as cur:
        if cur.execute("SELECT IS_SRVROLEMEMBER('sysadmin')").fetchone()[0] != 1:
            raise ValueError("This command is for your local SQL administrator only.")
        name = input("NEW local test administrator username: ").strip()
        pwd = getpass("New Password (15-128 characters): ")
        if pwd != getpass("Confirm Password: "):
            raise ValueError("Passwords differ.")
        digest, salt = credentials(name, pwd)
        db.add_user(cur, name, digest, salt, "Administrator")
    print("New application administrator created.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=("check", "setup", "create-admin", "serve"))
    args = p.parse_args()
    if args.command == "check":
        with db.transaction(db.connect) as cur:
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
        setup()
    elif args.command == "create-admin":
        create_admin()
    else:
        settings = db.config()
        if len(settings.get("FLASK_SECRET_KEY", "")) < 32:
            raise ValueError(
                "A private .env is required. See MEMBER1.md or run the setup command."
            )
        check_app(settings)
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
            "— check MEMBER1.md. No passwords are printed.",
            file=sys.stderr,
        )
        sys.exit(1)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
