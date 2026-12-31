"""PawCare SQL Server connections. Read VM-specific settings from the project .env."""

from contextlib import contextmanager
from pathlib import Path

import pyodbc
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
LOCAL = ROOT / "pawcare-local.env"
PLACEHOLDERS = {
    "DB_USER": "your_sql_login",
    "DB_PASSWORD": "replace_with_local_password",
    "FLASK_SECRET_KEY": "replace_with_random_secret",
}


def _read(path):
    items = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
    return {key: value or "" for key, value in items.items()}


def config():
    if not ENV.is_file():
        raise ValueError("Copy .env.example to .env, then set your SQL Server details.")
    return _read(ENV)


def has_credentials(settings):
    return any(
        settings.get(key, "") not in ("", placeholder)
        for key, placeholder in PLACEHOLDERS.items()
        if key in ("DB_USER", "DB_PASSWORD")
    )


def app_config(settings):
    """Manual credentials win. A setup-generated file can supply secrets only."""
    values = settings.copy()
    if not has_credentials(values) and LOCAL.is_file():
        saved = _read(LOCAL)
        for key in ("DB_SERVER", "DB_NAME"):
            if saved.get(key, "").casefold() != values.get(key, "").casefold():
                raise ValueError(
                    "Saved login belongs to another target. Check DB_SERVER and DB_NAME "
                    "or set the new target's own credentials in .env."
                )
        for key, placeholder in PLACEHOLDERS.items():
            if values.get(key, "") in ("", placeholder):
                values[key] = saved.get(key, "")
    return values


def quoted(value):
    return "{" + value.replace("}", "}}") + "}"


def connect(settings=None, *, windows=False):
    if settings is None:
        settings = config()
        if not windows:
            settings = app_config(settings)
    server = settings.get("DB_SERVER", "").strip()
    database = settings.get("DB_NAME", "").strip()
    driver = settings.get("DB_DRIVER", "").strip()
    trust = settings.get("DB_TRUST_CERT", "no").strip().lower()
    if not server or "/" in server or any(c in server for c in ";{}\r\n\x00"):
        raise ValueError(r"Use your SSMS server name in DB_SERVER, e.g. HOST\INSTANCE.")
    if database != "PetClinicDB":
        raise ValueError("Set DB_NAME=PetClinicDB in .env.")
    if driver not in ("ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"):
        raise ValueError("Set DB_DRIVER to the full name of Microsoft ODBC Driver 17 or 18.")
    if driver not in pyodbc.drivers():
        raise ValueError("This Python environment cannot find " + driver)
    if trust not in ("yes", "no"):
        raise ValueError("Set DB_TRUST_CERT to yes or no in .env.")
    base = (
        f"DRIVER={quoted(driver)};SERVER={quoted(server)};DATABASE={quoted(database)};"
        f"Encrypt=yes;TrustServerCertificate={trust};"
    )
    if windows:
        # Reserved for explicitly requested CLI maintenance operations.
        auth = "Trusted_Connection=yes;"
    else:
        user = settings.get("DB_USER", "").strip()
        pwd = settings.get("DB_PASSWORD", "")
        if (not user or user.lower() in ("sa", PLACEHOLDERS["DB_USER"])
                or not pwd or pwd == PLACEHOLDERS["DB_PASSWORD"]):
            raise ValueError("Configure a dedicated SQL login in .env or run setup.")
        auth = f"UID={quoted(user)};PWD={quoted(pwd)};"
    return pyodbc.connect(base + auth, timeout=6, autocommit=False)


@contextmanager
def transaction(factory):
    con = factory()
    try:
        yield con.cursor()
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def counts(cur):
    return tuple(
        cur.execute(
            """SELECT DB_NAME(), (SELECT COUNT(*) FROM dbo.Users),
           (SELECT COUNT(*) FROM dbo.Owners)"""
        ).fetchone()
    )


def add_user(cur, username, digest, salt, role):
    result = cur.execute(
        """INSERT INTO dbo.Users (Username,PasswordHash,Salt,Role)
           OUTPUT INSERTED.UserID VALUES (?,?,?,?)""",
        username,
        digest,
        salt,
        role,
    )
    return result.fetchone()[0]
