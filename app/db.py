"""SQL Server access for the two PawCare account tables."""

import os
from contextlib import contextmanager
from pathlib import Path

import pyodbc
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
SERVER = r"localhost\SQL2022"
DATABASE = "PetClinicDB"
DRIVER = "ODBC Driver 17 for SQL Server"


def config():
    values = dotenv_values(ENV, interpolate=False)
    return {k: os.getenv(k, v or "") for k, v in values.items()}


def quoted(value):
    return "{" + value.replace("}", "}}") + "}"


def connect(settings=None):
    # Only the local command-line setup and diagnostic commands use Windows auth.
    local = settings is None
    settings = settings or {}
    server = settings.get("DB_SERVER", SERVER)
    db = settings.get("DB_NAME", DATABASE)
    driver = settings.get("DB_DRIVER", DRIVER)
    if db != DATABASE or driver not in (
        "ODBC Driver 17 for SQL Server",
        "ODBC Driver 18 for SQL Server",
    ):
        raise ValueError("Check DB_NAME and DB_DRIVER in .env.")
    if driver not in pyodbc.drivers():
        raise ValueError("Missing driver: " + driver)
    base = f"DRIVER={quoted(driver)};SERVER={quoted(server)};DATABASE={quoted(db)};Encrypt=yes;"
    # Local development uses the self-signed certificate of the loopback instance.
    base += (
        "TrustServerCertificate=yes;"
        if server.lower() == SERVER.lower()
        else "TrustServerCertificate=no;"
    )
    if local:
        auth = "Trusted_Connection=yes;"
    else:
        user, pwd = settings.get("DB_USER", ""), settings.get("DB_PASSWORD", "")
        if (
            not user
            or user.lower() in ("sa", "your_sql_login")
            or not pwd
            or pwd == "replace_with_local_password"
        ):
            raise ValueError("Configure a dedicated SQL login in .env.")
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

# Test database connection
if __name__ == "__main__":
    try:
        with transaction(connect) as cur:
            database, users, owners = counts(cur)

            print("Database connected successfully!")
            print("Database:", database)
            print("Total Users:", users)
            print("Total Owners:", owners)

    except (pyodbc.Error, ValueError) as e:
        print("Database connection failed:", e)
