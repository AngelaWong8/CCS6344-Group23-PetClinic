from contextlib import contextmanager
from datetime import date, datetime
import hmac

import pyodbc
from flask import (
    current_app,
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

bp = Blueprint("member2", __name__, template_folder="templates")

STAFF_ROLES = ("Receptionist", "Veterinarian", "Boarding Staff", "Administrator")
PET_WRITE_ROLES = ("Pet Owner", "Receptionist", "Veterinarian", "Administrator")
PET_DELETE_ROLES = ("Pet Owner", "Receptionist", "Administrator")
BOOKING_WRITE_ROLES = ("Pet Owner", "Receptionist", "Boarding Staff", "Administrator")

VACC_STATUSES = ("Valid", "Expired", "Pending")
SERVICE_TYPES = ("Consultation", "Boarding")
BOOKING_STATUSES = ("Scheduled", "Checked-In", "Completed", "Cancelled")
OWNER_BOOKING_STATUSES = ("Scheduled", "Cancelled")


def _open_conn():
        return current_app.config["DB_CONNECT"]()


def _current_user():
    """Returns (user_id, username, role) from g.user, or None."""
    user = getattr(g, "user", None)
    if not user:
        return None
    return int(user[0]), str(user[1]), str(user[2])


def _require_login(allowed_roles=None):
    user = _current_user()
    if user is None:
        return None, redirect(url_for("login"))
    if allowed_roles is not None and user[2] not in allowed_roles:
        abort(403)
    return user, None


def _check_csrf():
    sent = request.form.get("csrf", "")
    expected = session.get("csrf", "")
    if not expected or not hmac.compare_digest(sent, expected):
        abort(403)


@contextmanager
def _db_cursor(user_id=None, role=None):
    conn = _open_conn()
    cur = conn.cursor()
    try:
        # Sets SQL SESSION_CONTEXT with @read_only = 0 so pooled connections stay reusable
        if user_id is not None:
            cur.execute(
                "EXEC sys.sp_set_session_context @key = N'UserID', @value = ?, @read_only = 0;",
                int(user_id),
            )
        if role is not None:
            cur.execute(
                "EXEC sys.sp_set_session_context @key = N'Role', @value = ?, @read_only = 0;",
                str(role),
            )
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        # Always clear session context before returning the connection to the ODBC pool
        try:
            cur.execute(
                "EXEC sys.sp_set_session_context @key = N'UserID', @value = NULL, @read_only = 0;"
            )
            cur.execute(
                "EXEC sys.sp_set_session_context @key = N'Role', @value = NULL, @read_only = 0;"
            )
            conn.commit()
        except Exception:
            pass
        cur.close()
        conn.close()


def _parse_date(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    return date.fromisoformat(raw)


def _parse_dt(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return None
    # Accepts HTML datetime-local ("YYYY-MM-DDTHH:MM") or SQL strings
    return datetime.fromisoformat(raw.replace(" ", "T"))


def _to_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _get_owner_id_for_user(cur, user_id: int):
    cur.execute("SELECT OwnerID FROM dbo.Owners WHERE UserID = ?;", (user_id,))
    row = cur.fetchone()
    return int(row[0]) if row else None


def _list_owners(cur):
    cur.execute("SELECT OwnerID, FullName FROM dbo.Owners ORDER BY FullName;")
    return cur.fetchall()


def _list_accessible_pets(cur, user_id: int, role: str):
    if role == "Pet Owner":
        cur.execute(
            """
            SELECT p.PetID, p.PetName, p.Species, p.VaccinationStatus, p.VaccinationExpiryDate, o.FullName
            FROM dbo.Pets AS p
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
            WHERE o.UserID = ?
            ORDER BY p.PetID;
            """,
            (user_id,),
        )
    else:
        cur.execute(
            """
            SELECT p.PetID, p.PetName, p.Species, p.VaccinationStatus, p.VaccinationExpiryDate, o.FullName
            FROM dbo.Pets AS p
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
            ORDER BY p.PetID;
            """
        )
    return cur.fetchall()


def _validate_pet_form(form, is_staff: bool, cur, own_owner_id):
    errors = []
    pet_name = form.get("pet_name", "").strip()
    species = form.get("species", "").strip()
    breed = form.get("breed", "").strip() or None
    age_raw = form.get("age", "").strip()
    vacc_status = form.get("vaccination_status", "").strip()
    vacc_expiry_raw = form.get("vaccination_expiry_date", "").strip()
    allergies = form.get("allergies", "").strip() or None

    if not pet_name or len(pet_name) > 50:
        errors.append("Pet name is required (max 50 characters).")
    if not species or len(species) > 30:
        errors.append("Species is required (max 30 characters).")
    if breed and len(breed) > 50:
        errors.append("Breed must be 50 characters or fewer.")
    if allergies and len(allergies) > 200:
        errors.append("Allergies must be 200 characters or fewer.")

    age = None
    if age_raw != "":
        try:
            age = int(age_raw)
            if age < 0 or age > 50:
                errors.append("Age must be a whole number between 0 and 50.")
        except ValueError:
            errors.append("Age must be a valid integer.")

    if vacc_status not in VACC_STATUSES:
        errors.append("Invalid vaccination status.")

    vacc_expiry = None
    if vacc_expiry_raw:
        try:
            vacc_expiry = _parse_date(vacc_expiry_raw)
        except ValueError:
            errors.append("Vaccination expiry date must be YYYY-MM-DD.")
    elif vacc_status == "Valid":
        errors.append("Valid vaccination status requires an expiry date.")

    if is_staff:
        owner_raw = form.get("owner_id", "").strip()
        try:
            owner_id = int(owner_raw)
            cur.execute("SELECT 1 FROM dbo.Owners WHERE OwnerID = ?;", (owner_id,))
            if cur.fetchone() is None:
                errors.append("Selected owner does not exist.")
        except ValueError:
            owner_id = None
            errors.append("Please select a valid pet owner.")
    else:
        owner_id = own_owner_id
        if owner_id is None:
            errors.append("No owner profile is linked to your account.")

    data = {
        "owner_id": owner_id,
        "pet_name": pet_name,
        "species": species,
        "breed": breed,
        "age": age,
        "vaccination_status": vacc_status,
        "vaccination_expiry_date": vacc_expiry,
        "allergies": allergies,
    }
    return data, errors


def _validate_booking_form(form, cur, user_id: int, role: str, exclude_booking_id=None):
    errors = []
    pet_raw = form.get("pet_id", "").strip()
    service_type = form.get("service_type", "").strip()
    start_raw = form.get("start_datetime", "").strip()
    end_raw = form.get("end_datetime", "").strip()
    kennel_no = form.get("kennel_no", "").strip().upper() or None
    booking_status = form.get("booking_status", "Scheduled").strip() or "Scheduled"

    if exclude_booking_id is None:
        booking_status = "Scheduled"
    elif role == "Pet Owner" and booking_status not in OWNER_BOOKING_STATUSES:
        errors.append("Pet owners can only keep a booking Scheduled or set it to Cancelled.")
    elif booking_status not in BOOKING_STATUSES:
        errors.append("Invalid booking status.")

    pet_id = None
    pet_row = None
    try:
        pet_id = int(pet_raw)
        if role == "Pet Owner":
            cur.execute(
                """
                SELECT p.PetID, p.PetName, p.VaccinationStatus, p.VaccinationExpiryDate
                FROM dbo.Pets AS p
                INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
                WHERE p.PetID = ? AND o.UserID = ?;
                """,
                (pet_id, user_id),
            )
        else:
            cur.execute(
                """
                SELECT p.PetID, p.PetName, p.VaccinationStatus, p.VaccinationExpiryDate
                FROM dbo.Pets AS p
                WHERE p.PetID = ?;
                """,
                (pet_id,),
            )
        pet_row = cur.fetchone()
        if pet_row is None:
            errors.append("Selected pet was not found or is not accessible.")
    except ValueError:
        errors.append("Please select a valid pet.")

    if service_type not in SERVICE_TYPES:
        errors.append("Service type must be Consultation or Boarding.")

    start_dt = None
    end_dt = None
    try:
        start_dt = _parse_dt(start_raw)
        if start_dt is None:
            errors.append("Start date/time is required.")
    except ValueError:
        errors.append("Invalid start date/time format.")

    if end_raw:
        try:
            end_dt = _parse_dt(end_raw)
        except ValueError:
            errors.append("Invalid end date/time format.")
    elif service_type == "Boarding":
        errors.append("Boarding reservations require a check-out date/time.")

    if start_dt and end_dt and end_dt <= start_dt:
        errors.append("End date/time must be later than start date/time.")

    # Core PawCare business rules for Boarding
    if service_type == "Boarding" and booking_status != "Cancelled":
        if not kennel_no or len(kennel_no) > 10:
            errors.append("Kennel number is required for Boarding (max 10 characters, e.g. K-01).")

        if pet_row is not None and start_dt and end_dt:
            vacc_status = pet_row[2]
            vacc_expiry = _to_date(pet_row[3])
            if vacc_status != "Valid" or vacc_expiry is None:
                errors.append(
                    f"Boarding blocked: {pet_row[1]}'s vaccination status is '{vacc_status}' (must be Valid)."
                )
            elif vacc_expiry < end_dt.date():
                errors.append(
                    f"Boarding blocked: {pet_row[1]}'s vaccination expires on {vacc_expiry}, before check-out ({end_dt.date()})."
                )

        if kennel_no and start_dt and end_dt:
            if exclude_booking_id is None:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM dbo.Appointments_Boarding
                    WHERE ServiceType = 'Boarding'
                      AND BookingStatus <> 'Cancelled'
                      AND KennelNo = ?
                      AND StartDateTime < ?
                      AND EndDateTime > ?;
                    """,
                    (kennel_no, end_dt, start_dt),
                )
            else:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM dbo.Appointments_Boarding
                    WHERE ServiceType = 'Boarding'
                      AND BookingStatus <> 'Cancelled'
                      AND KennelNo = ?
                      AND StartDateTime < ?
                      AND EndDateTime > ?
                      AND BookingID <> ?;
                    """,
                    (kennel_no, end_dt, start_dt, exclude_booking_id),
                )
            if cur.fetchone()[0] > 0:
                errors.append(
                    f"Double-booking blocked: Kennel {kennel_no} is already occupied during that period."
                )
    elif service_type == "Consultation":
        kennel_no = None

    data = {
        "pet_id": pet_id,
        "service_type": service_type,
        "start_datetime": start_dt,
        "end_datetime": end_dt,
        "kennel_no": kennel_no,
        "booking_status": booking_status,
    }
    return data, errors


# --------------------------
# PETS ROUTES (CRUD + Search)
# --------------------------

@bp.route("/pets", methods=["GET"])
def pets_list():
    user, resp = _require_login()
    if resp:
        return resp
    user_id, _, role = user
    q = request.args.get("q", "").strip()

    with _db_cursor(user_id, role) as cur:
        # Parameterized query (?) prevents SQL injection (e.g. ' OR '1'='1)
        sql = """
            SELECT p.PetID, p.OwnerID, o.FullName, p.PetName, p.Species, p.Breed,
                   p.Age, p.VaccinationStatus, p.VaccinationExpiryDate, p.Allergies
            FROM dbo.Pets AS p
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
            WHERE 1 = 1
        """
        params = []
        if role == "Pet Owner":
            sql += " AND o.UserID = ?"
            params.append(user_id)
        if q:
            like = f"%{q}%"
            sql += " AND (p.PetName LIKE ? OR p.Species LIKE ? OR ISNULL(p.Breed, '') LIKE ?)"
            params.extend([like, like, like])
        sql += " ORDER BY p.PetID;"

        cur.execute(sql, params)
        pets = cur.fetchall()

    return render_template(
        "member2/pets.html",
        pets=pets,
        q=q,
        role=role,
        can_add=role in ("Pet Owner", "Receptionist", "Administrator"),
        can_edit=role in PET_WRITE_ROLES,
        can_delete=role in PET_DELETE_ROLES,
    )


@bp.route("/pets/new", methods=["GET", "POST"])
def pets_new():
    user, resp = _require_login(("Pet Owner", "Receptionist", "Administrator"))
    if resp:
        return resp
    user_id, _, role = user
    is_staff = role in STAFF_ROLES

    with _db_cursor(user_id, role) as cur:
        owners = _list_owners(cur) if is_staff else []
        own_owner_id = None if is_staff else _get_owner_id_for_user(cur, user_id)

        if request.method == "POST":
            _check_csrf()
            data, errors = _validate_pet_form(request.form, is_staff, cur, own_owner_id)
            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "member2/pet_form.html",
                    mode="new",
                    is_staff=is_staff,
                    owners=owners,
                    pet=request.form,
                    vacc_statuses=VACC_STATUSES,
                )

            cur.execute(
                """
                INSERT INTO dbo.Pets
                    (OwnerID, PetName, Species, Breed, Age, VaccinationStatus, VaccinationExpiryDate, Allergies)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    data["owner_id"],
                    data["pet_name"],
                    data["species"],
                    data["breed"],
                    data["age"],
                    data["vaccination_status"],
                    data["vaccination_expiry_date"],
                    data["allergies"],
                ),
            )
            flash(f"Pet '{data['pet_name']}' added.", "ok")
            return redirect(url_for("member2.pets_list"))

    return render_template(
        "member2/pet_form.html",
        mode="new",
        is_staff=is_staff,
        owners=owners,
        pet={},
        vacc_statuses=VACC_STATUSES,
    )


@bp.route("/pets/<int:pet_id>/edit", methods=["GET", "POST"])
def pets_edit(pet_id: int):
    user, resp = _require_login(PET_WRITE_ROLES)
    if resp:
        return resp
    user_id, _, role = user
    is_staff = role in STAFF_ROLES

    with _db_cursor(user_id, role) as cur:
        cur.execute(
            """
            SELECT p.PetID, p.OwnerID, p.PetName, p.Species, p.Breed, p.Age,
                   p.VaccinationStatus, p.VaccinationExpiryDate, p.Allergies, o.UserID
            FROM dbo.Pets AS p
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
            WHERE p.PetID = ?;
            """,
            (pet_id,),
        )
        row = cur.fetchone()
        if row is None:
            abort(404)
        if role == "Pet Owner" and int(row[9]) != user_id:
            abort(403)

        owners = _list_owners(cur) if is_staff else []
        own_owner_id = int(row[1]) if not is_staff else None

        if request.method == "POST":
            _check_csrf()
            data, errors = _validate_pet_form(request.form, is_staff, cur, own_owner_id)
            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "member2/pet_form.html",
                    mode="edit",
                    pet_id=pet_id,
                    is_staff=is_staff,
                    owners=owners,
                    pet=request.form,
                    vacc_statuses=VACC_STATUSES,
                )

            cur.execute(
                """
                UPDATE dbo.Pets
                SET OwnerID = ?, PetName = ?, Species = ?, Breed = ?, Age = ?,
                    VaccinationStatus = ?, VaccinationExpiryDate = ?, Allergies = ?
                WHERE PetID = ?;
                """,
                (
                    data["owner_id"],
                    data["pet_name"],
                    data["species"],
                    data["breed"],
                    data["age"],
                    data["vaccination_status"],
                    data["vaccination_expiry_date"],
                    data["allergies"],
                    pet_id,
                ),
            )
            flash(f"Pet '{data['pet_name']}' updated.", "ok")
            return redirect(url_for("member2.pets_list"))

    pet = {
        "owner_id": str(row[1]),
        "pet_name": row[2],
        "species": row[3],
        "breed": row[4] or "",
        "age": "" if row[5] is None else str(row[5]),
        "vaccination_status": row[6],
        "vaccination_expiry_date": "" if row[7] is None else str(row[7])[:10],
        "allergies": row[8] or "",
    }
    return render_template(
        "member2/pet_form.html",
        mode="edit",
        pet_id=pet_id,
        is_staff=is_staff,
        owners=owners,
        pet=pet,
        vacc_statuses=VACC_STATUSES,
    )


@bp.route("/pets/<int:pet_id>/delete", methods=["POST"])
def pets_delete(pet_id: int):
    user, resp = _require_login(PET_DELETE_ROLES)
    if resp:
        return resp
    _check_csrf()
    user_id, _, role = user

    try:
        with _db_cursor(user_id, role) as cur:
            if role == "Pet Owner":
                cur.execute(
                    """
                    DELETE p
                    FROM dbo.Pets AS p
                    INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
                    WHERE p.PetID = ? AND o.UserID = ?;
                    """,
                    (pet_id, user_id),
                )
            else:
                cur.execute("DELETE FROM dbo.Pets WHERE PetID = ?;", (pet_id,))
            if cur.rowcount == 0:
                flash("Pet not found or not accessible.", "error")
            else:
                flash(f"Pet #{pet_id} deleted.", "ok")
    except pyodbc.IntegrityError:
        flash(
            f"Cannot delete Pet #{pet_id}: it still has linked bookings or medical records.",
            "error",
        )
    return redirect(url_for("member2.pets_list"))


# -----------------------------------------
# APPOINTMENTS & BOARDING ROUTES (CRUD)
# -----------------------------------------

@bp.route("/bookings", methods=["GET"])
def bookings_list():
    user, resp = _require_login()
    if resp:
        return resp
    user_id, _, role = user

    with _db_cursor(user_id, role) as cur:
        sql = """
            SELECT b.BookingID, b.PetID, p.PetName, o.FullName, b.ServiceType,
                   b.StartDateTime, b.EndDateTime, b.KennelNo, b.BookingStatus,
                   p.VaccinationStatus, p.VaccinationExpiryDate
            FROM dbo.Appointments_Boarding AS b
            INNER JOIN dbo.Pets AS p ON p.PetID = b.PetID
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
        """
        params = []
        if role == "Pet Owner":
            sql += " WHERE o.UserID = ?"
            params.append(user_id)
        sql += " ORDER BY b.StartDateTime DESC, b.BookingID DESC;"

        cur.execute(sql, params)
        bookings = cur.fetchall()

    return render_template(
        "member2/bookings.html",
        bookings=bookings,
        role=role,
        can_write=role in BOOKING_WRITE_ROLES,
    )


@bp.route("/bookings/new", methods=["GET", "POST"])
def bookings_new():
    user, resp = _require_login(BOOKING_WRITE_ROLES)
    if resp:
        return resp
    user_id, _, role = user

    with _db_cursor(user_id, role) as cur:
        pets = _list_accessible_pets(cur, user_id, role)

        if request.method == "POST":
            _check_csrf()
            data, errors = _validate_booking_form(request.form, cur, user_id, role)
            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "member2/booking_form.html",
                    mode="new",
                    pets=pets,
                    booking=request.form,
                    service_types=SERVICE_TYPES,
                    statuses=OWNER_BOOKING_STATUSES if role == "Pet Owner" else BOOKING_STATUSES,
                )

            cur.execute(
                """
                INSERT INTO dbo.Appointments_Boarding
                    (PetID, ServiceType, StartDateTime, EndDateTime, KennelNo, BookingStatus)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    data["pet_id"],
                    data["service_type"],
                    data["start_datetime"],
                    data["end_datetime"],
                    data["kennel_no"],
                    "Scheduled",
                ),
            )
            flash("Booking created.", "ok")
            return redirect(url_for("member2.bookings_list"))

    return render_template(
        "member2/booking_form.html",
        mode="new",
        pets=pets,
        booking={"service_type": "Consultation", "booking_status": "Scheduled"},
        service_types=SERVICE_TYPES,
        statuses=OWNER_BOOKING_STATUSES if role == "Pet Owner" else BOOKING_STATUSES,
    )


@bp.route("/bookings/<int:booking_id>/edit", methods=["GET", "POST"])
def bookings_edit(booking_id: int):
    user, resp = _require_login(BOOKING_WRITE_ROLES)
    if resp:
        return resp
    user_id, _, role = user

    with _db_cursor(user_id, role) as cur:
        cur.execute(
            """
            SELECT b.BookingID, b.PetID, b.ServiceType, b.StartDateTime, b.EndDateTime,
                   b.KennelNo, b.BookingStatus, o.UserID
            FROM dbo.Appointments_Boarding AS b
            INNER JOIN dbo.Pets AS p ON p.PetID = b.PetID
            INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
            WHERE b.BookingID = ?;
            """,
            (booking_id,),
        )
        row = cur.fetchone()
        if row is None:
            abort(404)
        if role == "Pet Owner" and int(row[7]) != user_id:
            abort(403)

        pets = _list_accessible_pets(cur, user_id, role)
        statuses = OWNER_BOOKING_STATUSES if role == "Pet Owner" else BOOKING_STATUSES

        if request.method == "POST":
            _check_csrf()
            data, errors = _validate_booking_form(
                request.form, cur, user_id, role, exclude_booking_id=booking_id
            )
            if errors:
                for err in errors:
                    flash(err, "error")
                return render_template(
                    "member2/booking_form.html",
                    mode="edit",
                    booking_id=booking_id,
                    pets=pets,
                    booking=request.form,
                    service_types=SERVICE_TYPES,
                    statuses=statuses,
                )

            cur.execute(
                """
                UPDATE dbo.Appointments_Boarding
                SET PetID = ?, ServiceType = ?, StartDateTime = ?, EndDateTime = ?,
                    KennelNo = ?, BookingStatus = ?
                WHERE BookingID = ?;
                """,
                (
                    data["pet_id"],
                    data["service_type"],
                    data["start_datetime"],
                    data["end_datetime"],
                    data["kennel_no"],
                    data["booking_status"],
                    booking_id,
                ),
            )
            flash(f"Booking #{booking_id} updated.", "ok")
            return redirect(url_for("member2.bookings_list"))

    booking = {
        "pet_id": str(row[1]),
        "service_type": row[2],
        "start_datetime": row[3].strftime("%Y-%m-%dT%H:%M") if row[3] else "",
        "end_datetime": row[4].strftime("%Y-%m-%dT%H:%M") if row[4] else "",
        "kennel_no": row[5] or "",
        "booking_status": row[6],
    }
    return render_template(
        "member2/booking_form.html",
        mode="edit",
        booking_id=booking_id,
        pets=pets,
        booking=booking,
        service_types=SERVICE_TYPES,
        statuses=statuses,
    )


@bp.route("/bookings/<int:booking_id>/delete", methods=["POST"])
def bookings_delete(booking_id: int):
    user, resp = _require_login(BOOKING_WRITE_ROLES)
    if resp:
        return resp
    _check_csrf()
    user_id, _, role = user

    try:
        with _db_cursor(user_id, role) as cur:
            if role == "Pet Owner":
                cur.execute(
                    """
                    DELETE b
                    FROM dbo.Appointments_Boarding AS b
                    INNER JOIN dbo.Pets AS p ON p.PetID = b.PetID
                    INNER JOIN dbo.Owners AS o ON o.OwnerID = p.OwnerID
                    WHERE b.BookingID = ? AND o.UserID = ?;
                    """,
                    (booking_id, user_id),
                )
            else:
                cur.execute(
                    "DELETE FROM dbo.Appointments_Boarding WHERE BookingID = ?;",
                    (booking_id,),
                )
            if cur.rowcount == 0:
                flash("Booking not found or not accessible.", "error")
            else:
                flash(f"Booking #{booking_id} deleted.", "ok")
    except pyodbc.IntegrityError:
        flash(
            f"Cannot delete Booking #{booking_id}: it is already linked to an invoice.",
            "error",
        )
    return redirect(url_for("member2.bookings_list"))