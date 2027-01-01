# Member 3 — Medical Records & Combined Invoicing

This document explains how to configure, run, and verify the Member 3 module (**Medical Records** and **Combined Invoicing & Reporting**) inside the PawCare Flask application.

## Prerequisites
- Complete the Member 1 setup first (`01_create_schema.sql`, `02_seed_data.sql`, Python virtual environment, `requirements.txt`, and `.env` / `pawcare-local.env`).
- No additional Python packages are required beyond `requirements.txt`.
- Because all queries use `app/db.py` (`DB_SERVER`, `DB_DRIVER`, `DB_TRUST_CERT` from `.env`), no hardcoded SQL Server instance names are used.

## Database Permissions (Least Privilege)
Member 3 extends the Flask SQL login with table- and column-level permissions only (no `db_owner` or `sysadmin` membership).

1. Open **SSMS** and connect to your SQL Server instance using **Windows Authentication**.
2. Open **`database/03_member3_grants.sql`**.
3. If your local Flask SQL login is not named `pawcare_app` (for example, `PawCareM1_xxxxx` created by `run_member1.py setup`), replace `[pawcare_app]` with your login name.
4. Execute the script and confirm `Commands completed successfully.`

Permissions granted:
- `dbo.Pets`: `SELECT`, plus `UPDATE` on `(VaccinationStatus, VaccinationExpiryDate)` only
- `dbo.Appointments_Boarding`: `SELECT`
- `dbo.Medical_Records`: `SELECT, INSERT, UPDATE, DELETE`
- `dbo.Invoices`: `SELECT, INSERT`, plus `UPDATE` on `(PaymentStatus)` only

## Files Added / Updated
- `app/medical_billing.py` — Flask Blueprint (`member3`) for medical records, vaccination updates, combined invoicing, payment updates, and revenue/occupancy summary
- `app/static/member3.css` — Module styling aligned with `clinic.css`
- `app/static/member3.js` — CSP-compliant interactive behavior (vaccination toggle, booking/record filtering, live RM total preview, delete/pay confirmations)
- `app/templates/member3/medical_records.html` — Clinical records list (Vet CRUD; Admin read-only)
- `app/templates/member3/medical_record_form.html` — Add/edit medical record form with optional pet vaccination update
- `app/templates/member3/invoices.html` — Combined invoice list and staff revenue/occupancy summary cards
- `app/templates/member3/invoice_generate.html` — Combined invoice generator for Receptionists
- `database/03_member3_grants.sql` — Least-privilege SQL `GRANT` script
- `app/web.py` — Registers the `member3` Blueprint and redirects Veterinarians to `/medical-records` on sign-in
- `app/templates/member1/base.html` — Adds role-based navigation links for Medical Records and Invoices

## Routes & Role-Based Access Control (RBAC)

| Route | Methods | Allowed Roles | Behavior |
| :--- | :--- | :--- | :--- |
| `/medical-records` | `GET` | `Veterinarian`, `Administrator` | Lists medical records and linked invoice status (`Administrator` is read-only) |
| `/medical-records/new` | `GET`, `POST` | `Veterinarian` | Creates a medical record and optionally updates `Pets.VaccinationStatus` and `VaccinationExpiryDate` |
| `/medical-records/<id>/edit` | `GET`, `POST` | `Veterinarian` | Updates an existing medical record and optional vaccination fields |
| `/medical-records/<id>/delete` | `POST` | `Veterinarian` | Deletes an un-invoiced medical record (blocked if already linked to an invoice) |
| `/invoices` | `GET` | `Receptionist`, `Administrator`, `Pet Owner` | Staff view all invoices plus revenue/occupancy summary; `Pet Owner` sees only their own invoices |
| `/invoices/generate` | `GET`, `POST` | `Receptionist` | Creates a combined clinic + boarding invoice (`TotalAmount` calculated server-side) |
| `/invoices/<id>/pay` | `POST` | `Receptionist` | Marks an `Unpaid` invoice as `Paid` |

All unauthorized roles (including `Boarding Staff` on all Member 3 routes, `Receptionist`/`Pet Owner` on `/medical-records`, and `Veterinarian` on `/invoices`) receive HTTP **403 Denied**.

## Security & Integration Notes
- **Clinical privacy:** `Diagnosis` and `Prescription` are never queried or rendered on `/invoices` or `/invoices/generate`.
- **SQL Injection & CSRF:** Every query uses `pyodbc` parameterized placeholders (`?`), and every `POST` form includes Member 1's CSRF token.
- **CSP compliance:** All styling and scripts live in external static files (`member3.css` and `member3.js`) with no inline `<script>` or `style` attributes.
- **Server-side billing integrity:** `TotalAmount = ClinicFee + BoardingFee` is recalculated on the server and validated against non-negative bounds before saving.
- **Task 5 RLS compatibility:** All Member 3 queries run through Member 1's shared `transaction(connect)` helper in `app/db.py`, so SQL Server `SESSION_CONTEXT` changes added for Row-Level Security (RLS) will apply automatically to `dbo.Invoices`.

## Quick Verification
1. Run `python run_member1.py check-app` to confirm the restricted SQL login connects cleanly.
2. Run `python run_member1.py serve` and open `http://127.0.0.1:5000`.
3. Verify each role:
   - **Veterinarian:** Create, edit, and delete a test medical record (with vaccination update); confirm `/invoices` returns `403`.
   - **Receptionist:** Generate a combined invoice for an un-invoiced booking, mark an unpaid invoice as `Paid`, and confirm `/medical-records` returns `403`.
   - **Pet Owner:** Open `/invoices` and confirm only that owner's invoices appear; confirm `/medical-records` and `/invoices/generate` return `403`.
   - **Administrator:** Confirm `/medical-records` and `/invoices` open in read-only mode.
   - **Boarding Staff:** Confirm `/medical-records` and `/invoices` return `403`.