from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps
from flask import Blueprint, Flask, render_template, request, redirect, url_for, session, flash

medical_billing_bp = Blueprint("medical_billing", __name__)

DAILY_BOARDING_RATE = Decimal("50.00")

# ==========================================================
# TEMPORARY SAMPLE DATA (Replaced with pyodbc SQL later)
# Matches Group 23 ERD & Data Dictionary column names
# ==========================================================
SAMPLE_PETS = [
    {"PetID": 1, "PetName": "Milo",  "Species": "Cat",    "OwnerID": 1, "OwnerUserID": 1, "OwnerName": "Aina Syafiqah"},
    {"PetID": 2, "PetName": "Buddy", "Species": "Dog",    "OwnerID": 1, "OwnerUserID": 1, "OwnerName": "Aina Syafiqah"},
    {"PetID": 3, "PetName": "Coco",  "Species": "Rabbit", "OwnerID": 2, "OwnerUserID": 6, "OwnerName": "Daniel Lim"},
]

SAMPLE_BOOKINGS = [
    {
        "BookingID": 1,
        "PetID": 1,
        "PetName": "Milo",
        "OwnerID": 1,
        "OwnerUserID": 1,
        "OwnerName": "Aina Syafiqah",
        "ServiceType": "Consultation",
        "StartDateTime": "2026-12-28 10:00:00",
        "EndDateTime": "2026-12-28 10:45:00",
        "KennelNo": None,
        "BookingStatus": "Completed",
    },
    {
        "BookingID": 2,
        "PetID": 2,
        "PetName": "Buddy",
        "OwnerID": 1,
        "OwnerUserID": 1,
        "OwnerName": "Aina Syafiqah",
        "ServiceType": "Boarding",
        "StartDateTime": "2026-12-29 09:00:00",
        "EndDateTime": "2027-01-01 09:00:00",  # 3 days -> RM 150.00
        "KennelNo": "K-02",
        "BookingStatus": "Checked-In",
    },
    {
        "BookingID": 3,
        "PetID": 3,
        "PetName": "Coco",
        "OwnerID": 2,
        "OwnerUserID": 6,
        "OwnerName": "Daniel Lim",
        "ServiceType": "Boarding",
        "StartDateTime": "2026-12-26 10:00:00",
        "EndDateTime": "2026-12-28 10:00:00",  # 2 days -> RM 100.00
        "KennelNo": "K-05",
        "BookingStatus": "Completed",
    },
    {
        "BookingID": 4,
        "PetID": 3,
        "PetName": "Coco",
        "OwnerID": 2,
        "OwnerUserID": 6,
        "OwnerName": "Daniel Lim",
        "ServiceType": "Consultation",
        "StartDateTime": "2026-12-30 14:00:00",
        "EndDateTime": "2026-12-30 14:30:00",
        "KennelNo": None,
        "BookingStatus": "Completed",
    },
]

SAMPLE_MEDICAL_RECORDS = [
    {
        "RecordID": 1,
        "PetID": 1,
        "PetName": "Milo",
        "Species": "Cat",
        "OwnerName": "Aina Syafiqah",
        "VetUserID": 3,
        "VisitDate": "2026-12-28",
        "Diagnosis": "Mild ear infection",
        "Prescription": "Ear drops 2x daily for 7 days",
        "TreatmentFee": Decimal("85.00"),
    }
]

SAMPLE_INVOICES = [
    {
        "InvoiceID": 1,
        "BookingID": 1,
        "ServiceType": "Consultation",
        "PetName": "Milo",
        "RecordID": 1,
        "OwnerID": 1,
        "OwnerUserID": 1,
        "OwnerName": "Aina Syafiqah",
        "ClinicFee": Decimal("85.00"),
        "BoardingFee": Decimal("0.00"),
        "TotalAmount": Decimal("85.00"),
        "PaymentStatus": "Unpaid",
        "IssuedDate": "2026-12-28",
    },
    {
        "InvoiceID": 2,
        "BookingID": 3,
        "ServiceType": "Boarding",
        "PetName": "Coco",
        "RecordID": None,
        "OwnerID": 2,
        "OwnerUserID": 6,
        "OwnerName": "Daniel Lim",
        "ClinicFee": Decimal("0.00"),
        "BoardingFee": Decimal("100.00"),
        "TotalAmount": Decimal("100.00"),
        "PaymentStatus": "Paid",
        "IssuedDate": "2026-12-28",
    },
]


def calculate_boarding_fee(booking):
    """Calculates boarding stay subtotal at RM 50.00/day for Boarding bookings."""
    if booking["ServiceType"] != "Boarding":
        return Decimal("0.00")
    if booking["StartDateTime"] and booking["EndDateTime"]:
        start_dt = datetime.strptime(booking["StartDateTime"], "%Y-%m-%d %H:%M:%S")
        end_dt = datetime.strptime(booking["EndDateTime"], "%Y-%m-%d %H:%M:%S")
        days = max((end_dt.date() - start_dt.date()).days, 1)
    else:
        days = 1
    return (DAILY_BOARDING_RATE * days).quantize(Decimal("0.01"))


def roles_required(*allowed_roles):
    """Checks the active user role (matches ERD Users.Role values)."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            current_role = session.get("role")
            if current_role not in allowed_roles:
                flash(
                    f"Access Denied (403): Role '{current_role}' is not permitted to access this page.",
                    "danger",
                )
                return render_template("medical/layout.html"), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ==========================================================
# PART A: MEDICAL RECORDS ROUTES (Vet & Admin)
# ==========================================================

@medical_billing_bp.route("/medical-records")
@roles_required("Vet", "Admin")
def list_medical_records():
    return render_template("medical/list.html", records=SAMPLE_MEDICAL_RECORDS)


@medical_billing_bp.route("/medical-records/add", methods=["GET", "POST"])
@roles_required("Vet")
def add_medical_record():
    if request.method == "POST":
        try:
            pet_id = int(request.form["pet_id"])
            treatment_fee = Decimal(request.form["treatment_fee"]).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation, KeyError):
            flash("Please select a valid pet and enter a valid fee.", "danger")
            return redirect(url_for("medical_billing.add_medical_record"))

        diagnosis = request.form.get("diagnosis", "").strip()
        prescription = request.form.get("prescription", "").strip()

        if not diagnosis or not prescription or treatment_fee < 0:
            flash("Diagnosis, Prescription, and a non-negative Treatment Fee are required.", "danger")
            return redirect(url_for("medical_billing.add_medical_record"))

        pet = next((p for p in SAMPLE_PETS if p["PetID"] == pet_id), None)
        if not pet:
            flash("Selected pet was not found.", "danger")
            return redirect(url_for("medical_billing.add_medical_record"))

        next_id = max((r["RecordID"] for r in SAMPLE_MEDICAL_RECORDS), default=0) + 1
        SAMPLE_MEDICAL_RECORDS.insert(0, {
            "RecordID": next_id,
            "PetID": pet["PetID"],
            "PetName": pet["PetName"],
            "Species": pet["Species"],
            "OwnerName": pet["OwnerName"],
            "VetUserID": session.get("user_id", 3),
            "VisitDate": date.today().isoformat(),
            "Diagnosis": diagnosis,
            "Prescription": prescription,
            "TreatmentFee": treatment_fee,
        })
        flash(f"Medical Record #{next_id} saved!", "success")
        return redirect(url_for("medical_billing.list_medical_records"))

    return render_template("medical/form.html", pets=SAMPLE_PETS, record=None)


@medical_billing_bp.route("/medical-records/edit/<int:record_id>", methods=["GET", "POST"])
@roles_required("Vet")
def edit_medical_record(record_id):
    record = next((r for r in SAMPLE_MEDICAL_RECORDS if r["RecordID"] == record_id), None)
    if not record:
        flash("Medical record not found.", "danger")
        return redirect(url_for("medical_billing.list_medical_records"))

    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        prescription = request.form.get("prescription", "").strip()
        try:
            treatment_fee = Decimal(request.form["treatment_fee"]).quantize(Decimal("0.01"))
        except (ValueError, InvalidOperation, KeyError):
            flash("Invalid treatment fee.", "danger")
            return redirect(url_for("medical_billing.edit_medical_record", record_id=record_id))

        if not diagnosis or not prescription or treatment_fee < 0:
            flash("Diagnosis, Prescription, and a non-negative fee are required.", "danger")
            return redirect(url_for("medical_billing.edit_medical_record", record_id=record_id))

        record["Diagnosis"] = diagnosis
        record["Prescription"] = prescription
        record["TreatmentFee"] = treatment_fee
        flash(f"Medical Record #{record_id} updated.", "success")
        return redirect(url_for("medical_billing.list_medical_records"))

    return render_template("medical/form.html", pets=SAMPLE_PETS, record=record)


@medical_billing_bp.route("/medical-records/delete/<int:record_id>", methods=["POST"])
@roles_required("Vet", "Admin")
def delete_medical_record(record_id):
    global SAMPLE_MEDICAL_RECORDS
    # Protect foreign-key integrity: block deletion if already linked to an invoice
    if any(inv["RecordID"] == record_id for inv in SAMPLE_INVOICES):
        flash(f"Cannot delete Medical Record #{record_id} because it is already linked to an invoice.", "warning")
        return redirect(url_for("medical_billing.list_medical_records"))

    SAMPLE_MEDICAL_RECORDS = [r for r in SAMPLE_MEDICAL_RECORDS if r["RecordID"] != record_id]
    flash(f"Medical Record #{record_id} deleted.", "info")
    return redirect(url_for("medical_billing.list_medical_records"))


# ==========================================================
# PART B: COMBINED INVOICING ROUTES (Receptionist, Admin, Owner)
# ==========================================================

@medical_billing_bp.route("/invoices")
@roles_required("Receptionist", "Admin", "Owner")
def list_invoices():
    if session.get("role") == "Owner":
        visible_invoices = [
            inv for inv in SAMPLE_INVOICES
            if inv["OwnerUserID"] == session.get("user_id", 1)
        ]
    else:
        visible_invoices = SAMPLE_INVOICES

    paid_total = sum(
        (inv["TotalAmount"] for inv in visible_invoices if inv["PaymentStatus"] == "Paid"),
        Decimal("0.00"),
    )
    unpaid_total = sum(
        (inv["TotalAmount"] for inv in visible_invoices if inv["PaymentStatus"] == "Unpaid"),
        Decimal("0.00"),
    )

    return render_template(
        "invoices/list.html",
        invoices=visible_invoices,
        paid_total=paid_total,
        unpaid_total=unpaid_total,
    )


@medical_billing_bp.route("/invoices/generate", methods=["GET", "POST"])
@roles_required("Receptionist", "Admin")
def generate_invoice():
    invoiced_booking_ids = {inv["BookingID"] for inv in SAMPLE_INVOICES}

    if request.method == "POST":
        try:
            booking_id = int(request.form["booking_id"])
            record_id_raw = request.form.get("record_id", "").strip()
            record_id = int(record_id_raw) if record_id_raw else None
        except (ValueError, KeyError):
            flash("Invalid booking or medical record selection.", "danger")
            return redirect(url_for("medical_billing.generate_invoice"))

        if booking_id in invoiced_booking_ids:
            flash(f"Booking #{booking_id} already has an invoice.", "warning")
            return redirect(url_for("medical_billing.list_invoices"))

        booking = next((b for b in SAMPLE_BOOKINGS if b["BookingID"] == booking_id), None)
        if not booking:
            flash("Selected booking was not found.", "danger")
            return redirect(url_for("medical_billing.generate_invoice"))

        clinic_fee = Decimal("0.00")
        if record_id is not None:
            med = next((r for r in SAMPLE_MEDICAL_RECORDS if r["RecordID"] == record_id), None)
            if not med or med["PetID"] != booking["PetID"]:
                flash("Selected medical record does not match the booked pet.", "danger")
                return redirect(url_for("medical_billing.generate_invoice"))
            clinic_fee = med["TreatmentFee"]

        boarding_fee = calculate_boarding_fee(booking)
        total_amount = (clinic_fee + boarding_fee).quantize(Decimal("0.01"))
        next_id = max((inv["InvoiceID"] for inv in SAMPLE_INVOICES), default=0) + 1

        SAMPLE_INVOICES.insert(0, {
            "InvoiceID": next_id,
            "BookingID": booking["BookingID"],
            "ServiceType": booking["ServiceType"],
            "PetName": booking["PetName"],
            "RecordID": record_id,
            "OwnerID": booking["OwnerID"],
            "OwnerUserID": booking["OwnerUserID"],
            "OwnerName": booking["OwnerName"],
            "ClinicFee": clinic_fee,
            "BoardingFee": boarding_fee,
            "TotalAmount": total_amount,
            "PaymentStatus": "Unpaid",
            "IssuedDate": date.today().isoformat(),
        })
        flash(f"Combined Invoice #{next_id} generated (Total: RM {total_amount:.2f}).", "success")
        return redirect(url_for("medical_billing.list_invoices"))

    # GET: Only show bookings without an invoice yet (enforces UNIQUE BookingID)
    uninvoiced_bookings = []
    for b in SAMPLE_BOOKINGS:
        if b["BookingID"] not in invoiced_booking_ids:
            b_copy = dict(b)
            b_copy["EstimatedBoardingFee"] = calculate_boarding_fee(b)
            uninvoiced_bookings.append(b_copy)

    return render_template(
        "invoices/generate.html",
        uninvoiced_bookings=uninvoiced_bookings,
        records=SAMPLE_MEDICAL_RECORDS,
    )


@medical_billing_bp.route("/invoices/pay/<int:invoice_id>", methods=["POST"])
@roles_required("Receptionist", "Admin")
def mark_invoice_paid(invoice_id):
    invoice = next((inv for inv in SAMPLE_INVOICES if inv["InvoiceID"] == invoice_id), None)
    if not invoice:
        flash("Invoice not found.", "danger")
        return redirect(url_for("medical_billing.list_invoices"))

    if invoice["PaymentStatus"] == "Unpaid":
        invoice["PaymentStatus"] = "Paid"
        flash(f"Invoice #{invoice_id} marked as Paid.", "success")
    return redirect(url_for("medical_billing.list_invoices"))


# ==========================================================
# STANDALONE PREVIEW RUNNER (For testing Member 3 pages solo)
# ==========================================================
if __name__ == "__main__":
    preview_app = Flask(__name__, template_folder="templates", static_folder="static")
    preview_app.secret_key = "pawcare-frontend-preview-key"
    preview_app.register_blueprint(medical_billing_bp)

    @preview_app.before_request
    def set_default_preview_session():
        session.setdefault("user_id", 3)
        session.setdefault("role", "Vet")

    @preview_app.route("/")
    def index():
        return redirect(url_for("medical_billing.list_medical_records"))

    @preview_app.route("/switch-role/<role_name>")
    def switch_role(role_name):
        if role_name in ("Vet", "Admin", "Receptionist", "BoardingStaff", "Owner"):
            session["role"] = role_name
            session["user_id"] = 1 if role_name == "Owner" else 3
        return redirect(request.referrer or url_for("medical_billing.list_medical_records"))

    preview_app.run(debug=True, port=5000)