import re
import secrets
from datetime import timedelta
from functools import wraps

import pyodbc
from flask import (
    Flask,
    abort,
    app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .db import add_user, transaction
from .security import STAFF, STATES, credentials, matches
from .medical_billing import create_blueprint as create_member3_bp

def contact(form):
    phone, email, address = (
        form.get(k, "").strip() for k in ("phone", "email", "address")
    )
    if (
        not re.fullmatch(r"[0-9+() -]{6,20}", phone)
        or sum(c.isdigit() for c in phone) < 6
    ):
        raise ValueError("Enter a valid phone number.")
    if (
        len(email) > 100
        or not email.isascii()
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
    ):
        raise ValueError("Enter a valid email address.")
    if not 1 <= len(address.encode("utf-16le")) // 2 <= 255:
        raise ValueError("Enter an address up to 255 characters.")
    return phone, email, address


def create_app(connect, key):
    app = Flask(__name__, static_url_path="/member1/static")
    app.config.update(
        SECRET_KEY=key,
        SESSION_COOKIE_NAME="pawcare_m1",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAX_CONTENT_LENGTH=32 * 1024,
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )

    def one(sql, *params):
        with transaction(connect) as cur:
            return cur.execute(sql, *params).fetchone()

    def require(*roles):
        def wrap(fn):
            @wraps(fn)
            def guarded(*args, **kwargs):
                if g.user is None:
                    return redirect(url_for("login"))
                if roles and g.user[2] not in roles:
                    abort(403)
                return fn(*args, **kwargs)

            return guarded

        return wrap

    @app.before_request
    def verify():
        g.user = None
        if request.endpoint == "static":
            return
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if (
                not token
                or not token.isascii()
                or not secrets.compare_digest(token, session.get("csrf", ""))
            ):
                abort(400, "Refresh the form and try again.")
        if "uid" in session:
            g.user = one(
                "SELECT UserID,Username,Role FROM dbo.Users WHERE UserID=? AND AccountStatus='Active'",
                session["uid"],
            )
            if not g.user or g.user[2] != session.get("role"):
                session.clear()
                g.user = None
                flash("Your session has ended. Sign in again.")
                return redirect(url_for("login"))
        session.setdefault("csrf", secrets.token_hex(32))

    @app.after_request
    def protect(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.errorhandler(pyodbc.Error)
    def db_error(exc):
        app.logger.error("Database operation failed, SQLSTATE %s", exc.args[0])
        return (
            "Database operation failed. Check the SQL connection and permissions.",
            503,
        )

    @app.errorhandler(403)
    def forbidden(exc):
        return render_template("member1/denied.html"), 403

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("home"))
        if request.method == "POST":
            name = request.form.get("username", "").strip()
            pwd = request.form.get("password", "")
            row = one(
                "SELECT UserID,PasswordHash,Salt,AccountStatus,Role FROM dbo.Users WHERE Username=?",
                name if name.isascii() and len(name) <= 50 else "",
            )
            if 0 < len(pwd) <= 128 and matches(pwd, row) and row[3] == "Active":
                with transaction(connect) as cur:
                    active = cur.execute(
                        """UPDATE dbo.Users SET LastLogin=SYSUTCDATETIME()
                        OUTPUT INSERTED.UserID WHERE UserID=? AND AccountStatus='Active' AND Role=?""",
                        row[0],
                        row[4],
                    ).fetchone()
                if active:
                    session.clear()
                    session.permanent = True
                    session.update(uid=row[0], role=row[4])
                    return redirect(url_for("home"))
            flash("Sign-in failed. Check your details or contact the clinic.")
        return render_template("member1/login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return redirect(url_for("home"))
        if request.method == "POST":
            f = request.form
            try:
                name = f.get("username", "").strip()
                pwd = f.get("password", "")
                if pwd != f.get("confirm", ""):
                    raise ValueError("The Passwords do not match.")
                full, ic = f.get("full", "").strip(), f.get("ic", "").strip()
                if not 1 <= len(full.encode("utf-16le")) // 2 <= 100:
                    raise ValueError("Enter your full name.")
                if not re.fullmatch(r"[A-Za-z0-9 -]{3,20}", ic):
                    raise ValueError(
                        "Use 3–20 letters, digits, spaces or hyphens for the ID."
                    )
                details = contact(f)
                digest, salt = credentials(name, pwd)
                with transaction(connect) as cur:
                    uid = add_user(cur, name, digest, salt, "Pet Owner")
                    cur.execute(
                        """INSERT INTO dbo.Owners
                        (UserID,FullName,IC_PassportNo,PhoneNo,Email,HomeAddress)
                        VALUES (?,?,?,?,?,?)""",
                        uid,
                        full,
                        ic,
                        *details,
                    )
                flash("Account created. Sign in with your new username.")
                return redirect(url_for("login"))
            except ValueError as exc:
                flash(str(exc))
            except pyodbc.IntegrityError:
                flash(
                    "Account could not be created. Check your details or try another username."
                )
        return render_template("member1/register.html")

    @app.get("/")
    @require()
    def home():
        if g.user[2] == "Pet Owner":
            return redirect(url_for("profile"))
        if g.user[2] == "Administrator":
            return redirect(url_for("admin"))
        if g.user[2] == "Receptionist":
            return redirect(url_for("directory"))
        if g.user[2] == "Veterinarian":
            return redirect(url_for("member3.medical_records"))
        return render_template("member1/home.html")

    @app.get("/owners")
    @require("Receptionist")
    def directory():
        with transaction(connect) as cur:
            rows = cur.execute(
                "SELECT OwnerID,FullName FROM dbo.Owners ORDER BY FullName"
            ).fetchall()
        return render_template("member1/directory.html", rows=rows)

    def edit_contact(owner_id=None):
        # The only interpolated column is chosen here, never read from a form.
        if owner_id is None:
            column, ident = "UserID", g.user[0]
        else:
            column, ident = "OwnerID", owner_id
        if request.method == "POST":
            try:
                fields = contact(request.form)
                with transaction(connect) as cur:
                    changed = cur.execute(
                        f"""UPDATE dbo.Owners SET PhoneNo=?,Email=?,HomeAddress=?
                      OUTPUT INSERTED.OwnerID WHERE {column}=?""",
                        *fields,
                        ident,
                    ).fetchone()
                    if not changed:
                        abort(404)
                flash("Contact details saved.")
                return redirect(request.path)
            except ValueError as exc:
                flash(str(exc))
        row = one(
            f"SELECT FullName,PhoneNo,Email,HomeAddress FROM dbo.Owners WHERE {column}=?",
            ident,
        )
        if not row:
            abort(404)
        return render_template("member1/profile.html", row=row)

    @app.route("/profile", methods=["GET", "POST"])
    @require("Pet Owner")
    def profile():
        return edit_contact()

    @app.route("/owners/<int:owner_id>", methods=["GET", "POST"])
    @require("Receptionist")
    def owner(owner_id):
        return edit_contact(owner_id)

    @app.get("/admin")
    @require("Administrator")
    def admin():
        with transaction(connect) as cur:
            rows = cur.execute(
                "SELECT UserID,Username,Role,AccountStatus,LastLogin FROM dbo.Users ORDER BY UserID"
            ).fetchall()
        return render_template(
            "member1/admin.html", rows=rows, staff=STAFF, states=STATES
        )

    @app.post("/admin/staff")
    @require("Administrator")
    def staff():
        role = request.form.get("role")
        if role not in STAFF:
            abort(400)
        try:
            name = request.form.get("username", "").strip()
            digest, salt = credentials(name, request.form.get("password", ""))
            with transaction(connect) as cur:
                add_user(cur, name, digest, salt, role)
            flash("Staff account created.")
        except ValueError as exc:
            flash(str(exc))
        except pyodbc.IntegrityError:
            flash("Account could not be created. Check the username.")
        return redirect(url_for("admin"))

    @app.post("/admin/users/<int:uid>")
    @require("Administrator")
    def manage(uid):
        state, role = request.form.get("status"), request.form.get("role")
        if state not in STATES:
            abort(400)
        with transaction(connect) as cur:
            row = cur.execute(
                "SELECT Role FROM dbo.Users WHERE UserID=?", uid
            ).fetchone()
            if not row:
                abort(404)
            if row[0] == "Administrator" or g.user[0] == uid:
                abort(403)
            if row[0] == "Pet Owner":
                if role and role != "Pet Owner":
                    abort(400)
                role = "Pet Owner"
            elif role not in STAFF:
                abort(400)
            if not cur.execute(
                """UPDATE dbo.Users SET AccountStatus=?, Role=?
                    OUTPUT INSERTED.UserID WHERE UserID=? AND Role=?""",
                state,
                role,
                uid,
                row[0],
            ).fetchone():
                abort(409)
        flash("Account updated.")
        return redirect(url_for("admin"))

    app.register_blueprint(create_member3_bp(connect))
    return app
