# CCS6344 Group 23 - PawCare Veterinary Clinic & Boarding Centre

Tech Stack: 
- Python (Flask, pyodbc, Waitress)
- SQL Server 2022 Developer Edition
- Windows Server 2022 & IIS

## Branches
- `main`: Integrated working app and SQL scripts
- `feature-auth-admin`: Member 1 (Users, Owners, Login, Admin)
- `feature-pets-boarding`: Member 2 (Pets, Appointments_Boarding)
- `feature-medical-billing`: Member 3 (Medical_Records, Invoices)

## Local Setup
1. Copy `.env.example` to `.env` and fill in your local SQL Server credentials (never commit `.env`).
2. Run `database/01_create_schema.sql` and `database/02_seed_data.sql` on SQL Server 2022 Developer Edition.
3. Create a virtual environment and run `pip install -r requirements.txt`.
