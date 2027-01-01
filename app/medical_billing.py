"""PawCare Member 3: Medical Records and Combined Invoicing Blueprint."""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

import pyodbc
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .db import transaction

BOARDING_RATE_PER_DAY = Decimal("50.00")
MAX_FEE = Decimal("99999999.99")
VACCINATION_STATUSES = ("Valid", "Expired", "Pending")


def _parse_fee(raw, label):
    text = (raw or "").strip()
    if not text:
        return Decimal("0.00")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Enter a valid amount for {label}.") from exc
    if not value.is_finite() or value < 0 or value > MAX_FEE:
        raise ValueError(f"{label} must be between 0.00 and 99,999,999.99.")
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_date(raw, label, *, required=True):
    text = (raw or "").strip()
    if not text:
        if required:
            raise ValueError(f"Enter a valid {label}.")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Enter a valid {label} (YYYY-MM-DD).") from exc


def _check_nvarchar255(raw, label):
    text = (raw or "").strip()
    if not 1 <= len(text.encode("utf-16le")) // 2 <= 255:
        raise ValueError(f"{label} is required and must be 255 characters or fewer.")
    return text


def _suggested_boarding_fee(service_type, start_dt, end_dt):
    if service_type != "Boarding":
        return Decimal("0.00")
    if start_dt and end_dt:
        days = max(1, (end_dt.date() - start_dt.date()).days)
    else:
        days = 1
    return (BOARDING_RATE_PER_DAY * days).quantize(Decimal("0.01"))


def create_blueprint(connect):
    bp = Blueprint("member3", __name__)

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

    # =========================================================================
    # MEDICAL RECORDS MODULE (Veterinarian CRUD; Administrator read-only)
    # =========================================================================

    @bp.get("/medical-records")
    @require("Veterinarian", "Administrator")
    def medical_records():
        with transaction(connect) as cur:
            rows = cur.execute(
                """
                SELECT m.RecordID, m.VisitDate, p.PetName, p.Species,
                       o.FullName AS OwnerName, u.Username AS VetUsername,
                       m.Diagnosis, m.Prescription, m.TreatmentFee,
                       p.VaccinationStatus, p.VaccinationExpiryDate,
                       i.InvoiceID
                FROM dbo.Medical_Records m
                JOIN dbo.Pets p ON m.PetID = p.PetID
                JOIN dbo.Owners o ON p.OwnerID = o.OwnerID
                JOIN dbo.Users u ON m.VetUserID = u.UserID
                LEFT JOIN dbo.Invoices i ON i.RecordID = m.RecordID
                ORDER BY m.VisitDate DESC, m.RecordID DESC
                """
            ).fetchall()
        return render_template(
            "member3/medical_records.html",
            records=rows,
            can_edit=(g.user[2] == "Veterinarian"),
        )

    @bp.route("/medical-records/new", methods=["GET", "POST"])
    @require("Veterinarian")
    def add_medical_record():
        with transaction(connect) as cur:
            pets = cur.execute(
                """
                SELECT p.PetID, p.PetName, p.Species, o.FullName,
                       p.VaccinationStatus, p.VaccinationExpiryDate
                FROM dbo.Pets p
                JOIN dbo.Owners o ON p.OwnerID = o.OwnerID
                ORDER BY p.PetName, p.PetID
                """
            ).fetchall()

        if request.method == "POST":
            f = request.form
            try:
                pet_id = int(f.get("pet_id", ""))
                visit_date = _parse_date(f.get("visit_date"), "visit date")
                diagnosis = _check_nvarchar255(f.get("diagnosis"), "Diagnosis")
                prescription = _check_nvarchar255(f.get("prescription"), "Prescription")
                fee = _parse_fee(f.get("treatment_fee"), "Treatment fee")
                update_vacc = f.get("update_vaccination") == "yes"
                vacc_status = f.get("vaccination_status", "").strip()
                vacc_expiry = _parse_date(
                    f.get("vaccination_expiry_date"),
                    "vaccination expiry date",
                    required=False,
                )
                if update_vacc and vacc_status not in VACCINATION_STATUSES:
                    raise ValueError("Choose a valid vaccination status.")

                with transaction(connect) as cur:
                    pet_exists = cur.execute(
                        "SELECT PetID FROM dbo.Pets WHERE PetID = ?", pet_id
                    ).fetchone()
                    if not pet_exists:
                        raise ValueError("Selected pet was not found.")

                    cur.execute(
                        """
                        INSERT INTO dbo.Medical_Records
                            (PetID, VetUserID, VisitDate, Diagnosis, Prescription, TreatmentFee)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        pet_id,
                        g.user[0],
                        visit_date,
                        diagnosis,
                        prescription,
                        fee,
                    )

                    if update_vacc:
                        cur.execute(
                            """
                            UPDATE dbo.Pets
                            SET VaccinationStatus = ?, VaccinationExpiryDate = ?
                            WHERE PetID = ?
                            """,
                            vacc_status,
                            vacc_expiry,
                            pet_id,
                        )

                flash("Medical record saved.")
                return redirect(url_for("member3.medical_records"))
            except ValueError as exc:
                flash(str(exc))

        return render_template(
            "member3/medical_record_form.html",
            mode="create",
            pets=pets,
            record=None,
            today=date.today().isoformat(),
            statuses=VACCINATION_STATUSES,
        )

    @bp.route("/medical-records/<int:record_id>/edit", methods=["GET", "POST"])
    @require("Veterinarian")
    def edit_medical_record(record_id):
        with transaction(connect) as cur:
            record = cur.execute(
                """
                SELECT m.RecordID, m.PetID, m.VisitDate, m.Diagnosis,
                       m.Prescription, m.TreatmentFee,
                       p.PetName, p.Species, o.FullName,
                       p.VaccinationStatus, p.VaccinationExpiryDate
                FROM dbo.Medical_Records m
                JOIN dbo.Pets p ON m.PetID = p.PetID
                JOIN dbo.Owners o ON p.OwnerID = o.OwnerID
                WHERE m.RecordID = ?
                """,
                record_id,
            ).fetchone()
        if not record:
            abort(404)

        if request.method == "POST":
            f = request.form
            try:
                visit_date = _parse_date(f.get("visit_date"), "visit date")
                diagnosis = _check_nvarchar255(f.get("diagnosis"), "Diagnosis")
                prescription = _check_nvarchar255(f.get("prescription"), "Prescription")
                fee = _parse_fee(f.get("treatment_fee"), "Treatment fee")
                update_vacc = f.get("update_vaccination") == "yes"
                vacc_status = f.get("vaccination_status", "").strip()
                vacc_expiry = _parse_date(
                    f.get("vaccination_expiry_date"),
                    "vaccination expiry date",
                    required=False,
                )
                if update_vacc and vacc_status not in VACCINATION_STATUSES:
                    raise ValueError("Choose a valid vaccination status.")

                with transaction(connect) as cur:
                    updated = cur.execute(
                        """
                        UPDATE dbo.Medical_Records
                        SET VisitDate = ?, Diagnosis = ?, Prescription = ?, TreatmentFee = ?
                        OUTPUT INSERTED.RecordID
                        WHERE RecordID = ?
                        """,
                        visit_date,
                        diagnosis,
                        prescription,
                        fee,
                        record_id,
                    ).fetchone()
                    if not updated:
                        abort(404)

                    if update_vacc:
                        cur.execute(
                            """
                            UPDATE dbo.Pets
                            SET VaccinationStatus = ?, VaccinationExpiryDate = ?
                            WHERE PetID = ?
                            """,
                            vacc_status,
                            vacc_expiry,
                            record[1],
                        )

                flash(f"Medical record #{record_id} updated.")
                return redirect(url_for("member3.medical_records"))
            except ValueError as exc:
                flash(str(exc))

        return render_template(
            "member3/medical_record_form.html",
            mode="edit",
            pets=[],
            record=record,
            today=date.today().isoformat(),
            statuses=VACCINATION_STATUSES,
        )

    @bp.post("/medical-records/<int:record_id>/delete")
    @require("Veterinarian")
    def delete_medical_record(record_id):
        with transaction(connect) as cur:
            linked = cur.execute(
                "SELECT InvoiceID FROM dbo.Invoices WHERE RecordID = ?",
                record_id,
            ).fetchone()
            if linked:
                flash(
                    f"Cannot delete record #{record_id} because it is linked to Invoice #{linked[0]}."
                )
                return redirect(url_for("member3.medical_records"))

            deleted = cur.execute(
                "DELETE FROM dbo.Medical_Records OUTPUT DELETED.RecordID WHERE RecordID = ?",
                record_id,
            ).fetchone()
            if not deleted:
                abort(404)

        flash(f"Medical record #{record_id} deleted.")
        return redirect(url_for("member3.medical_records"))

    # =========================================================================
    # COMBINED INVOICING & REPORTING (Receptionist, Administrator, Pet Owner)
    # =========================================================================

    @bp.get("/invoices")
    @require("Receptionist", "Administrator", "Pet Owner")
    def invoices():
        role = g.user[2]
        summary = None

        with transaction(connect) as cur:
            # Clinical Diagnosis/Prescription are intentionally excluded from invoices.
            if role == "Pet Owner":
                rows = cur.execute(
                    """
                    SELECT i.InvoiceID, i.IssuedDate, o.FullName AS OwnerName,
                           p.PetName, b.ServiceType, b.KennelNo,
                           i.BookingID, i.RecordID,
                           i.ClinicFee, i.BoardingFee, i.TotalAmount, i.PaymentStatus
                    FROM dbo.Invoices i
                    JOIN dbo.Owners o ON i.OwnerID = o.OwnerID
                    JOIN dbo.Appointments_Boarding b ON i.BookingID = b.BookingID
                    JOIN dbo.Pets p ON b.PetID = p.PetID
                    WHERE o.UserID = ?
                    ORDER BY i.IssuedDate DESC, i.InvoiceID DESC
                    """,
                    g.user[0],
                ).fetchall()
            else:
                rows = cur.execute(
                    """
                    SELECT i.InvoiceID, i.IssuedDate, o.FullName AS OwnerName,
                           p.PetName, b.ServiceType, b.KennelNo,
                           i.BookingID, i.RecordID,
                           i.ClinicFee, i.BoardingFee, i.TotalAmount, i.PaymentStatus
                    FROM dbo.Invoices i
                    JOIN dbo.Owners o ON i.OwnerID = o.OwnerID
                    JOIN dbo.Appointments_Boarding b ON i.BookingID = b.BookingID
                    JOIN dbo.Pets p ON b.PetID = p.PetID
                    ORDER BY i.IssuedDate DESC, i.InvoiceID DESC
                    """
                ).fetchall()

                rev = cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(CASE WHEN PaymentStatus = 'Paid' THEN TotalAmount ELSE 0 END), 0),
                        COALESCE(SUM(CASE WHEN PaymentStatus = 'Unpaid' THEN TotalAmount ELSE 0 END), 0),
                        COUNT(*)
                    FROM dbo.Invoices
                    """
                ).fetchone()
                occ = cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM dbo.Appointments_Boarding
                    WHERE ServiceType = 'Boarding'
                      AND BookingStatus IN ('Scheduled', 'Checked-In')
                    """
                ).fetchone()
                summary = {
                    "paid_revenue": rev[0],
                    "unpaid_revenue": rev[1],
                    "total_invoices": rev[2],
                    "active_boarding": occ[0],
                }

        return render_template(
            "member3/invoices.html",
            invoices=rows,
            summary=summary,
            can_manage=(role == "Receptionist"),
            is_owner=(role == "Pet Owner"),
        )

    @bp.route("/invoices/generate", methods=["GET", "POST"])
    @require("Receptionist")
    def generate_invoice():
        with transaction(connect) as cur:
            booking_rows = cur.execute(
                """
                SELECT b.BookingID, b.PetID, p.OwnerID, o.FullName, p.PetName,
                       b.ServiceType, b.StartDateTime, b.EndDateTime, b.KennelNo, b.BookingStatus
                FROM dbo.Appointments_Boarding b
                JOIN dbo.Pets p ON b.PetID = p.PetID
                JOIN dbo.Owners o ON p.OwnerID = o.OwnerID
                WHERE b.BookingStatus <> 'Cancelled'
                  AND NOT EXISTS (
                      SELECT 1 FROM dbo.Invoices i WHERE i.BookingID = b.BookingID
                  )
                ORDER BY b.StartDateTime DESC, b.BookingID DESC
                """
            ).fetchall()

            record_rows = cur.execute(
                """
                SELECT m.RecordID, m.PetID, p.PetName, m.VisitDate, m.TreatmentFee
                FROM dbo.Medical_Records m
                JOIN dbo.Pets p ON m.PetID = p.PetID
                WHERE NOT EXISTS (
                    SELECT 1 FROM dbo.Invoices i WHERE i.RecordID = m.RecordID
                )
                ORDER BY m.VisitDate DESC, m.RecordID DESC
                """
            ).fetchall()

        bookings = [
            {
                "booking_id": r[0],
                "pet_id": r[1],
                "owner_id": r[2],
                "owner_name": r[3],
                "pet_name": r[4],
                "service_type": r[5],
                "start_dt": r[6],
                "end_dt": r[7],
                "kennel_no": r[8],
                "status": r[9],
                "suggested_boarding_fee": _suggested_boarding_fee(r[5], r[6], r[7]),
            }
            for r in booking_rows
        ]

        if request.method == "POST":
            f = request.form
            try:
                booking_id = int(f.get("booking_id", ""))
                record_raw = f.get("record_id", "").strip()
                record_id = int(record_raw) if record_raw else None

                clinic_raw = f.get("clinic_fee", "").strip()
                boarding_fee = _parse_fee(f.get("boarding_fee"), "Boarding fee")

                with transaction(connect) as cur:
                    booking = cur.execute(
                        """
                        SELECT b.BookingID, b.PetID, p.OwnerID, b.BookingStatus
                        FROM dbo.Appointments_Boarding b
                        JOIN dbo.Pets p ON b.PetID = p.PetID
                        WHERE b.BookingID = ?
                        """,
                        booking_id,
                    ).fetchone()
                    if not booking or booking[3] == "Cancelled":
                        raise ValueError("Selected booking is invalid or cancelled.")

                    owner_id = booking[2]
                    pet_id = booking[1]

                    if record_id is not None:
                        rec = cur.execute(
                            "SELECT RecordID, PetID, TreatmentFee FROM dbo.Medical_Records WHERE RecordID = ?",
                            record_id,
                        ).fetchone()
                        if not rec:
                            raise ValueError("Selected medical record was not found.")
                        if rec[1] != pet_id:
                            raise ValueError(
                                "The selected medical record belongs to a different pet than the booking."
                            )
                        clinic_fee = (
                            _parse_fee(clinic_raw, "Clinic fee")
                            if clinic_raw
                            else Decimal(rec[2]).quantize(Decimal("0.01"))
                        )
                    else:
                        clinic_fee = _parse_fee(clinic_raw, "Clinic fee")

                    # Always calculate TotalAmount on the server to prevent form tampering.
                    total_amount = (clinic_fee + boarding_fee).quantize(Decimal("0.01"))
                    if total_amount <= 0:
                        raise ValueError(
                            "Combined invoice total must be greater than RM 0.00."
                        )

                    cur.execute(
                        """
                        INSERT INTO dbo.Invoices
                            (BookingID, RecordID, OwnerID, ClinicFee, BoardingFee, TotalAmount, PaymentStatus)
                        VALUES (?, ?, ?, ?, ?, ?, 'Unpaid')
                        """,
                        booking_id,
                        record_id,
                        owner_id,
                        clinic_fee,
                        boarding_fee,
                        total_amount,
                    )

                flash(f"Combined invoice created (RM {total_amount:.2f}).")
                return redirect(url_for("member3.invoices"))
            except ValueError as exc:
                flash(str(exc))
            except pyodbc.IntegrityError:
                flash(
                    "An invoice already exists for that booking or medical record."
                )

        return render_template(
            "member3/invoice_generate.html",
            bookings=bookings,
            records=record_rows,
        )

    @bp.post("/invoices/<int:invoice_id>/pay")
    @require("Receptionist")
    def mark_invoice_paid(invoice_id):
        with transaction(connect) as cur:
            updated = cur.execute(
                """
                UPDATE dbo.Invoices
                SET PaymentStatus = 'Paid'
                OUTPUT INSERTED.InvoiceID
                WHERE InvoiceID = ? AND PaymentStatus = 'Unpaid'
                """,
                invoice_id,
            ).fetchone()
            if not updated:
                flash(f"Invoice #{invoice_id} is already paid or could not be found.")
                return redirect(url_for("member3.invoices"))

        flash(f"Invoice #{invoice_id} marked as Paid.")
        return redirect(url_for("member3.invoices"))

    return bp