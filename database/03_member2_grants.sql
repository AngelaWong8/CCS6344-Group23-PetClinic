-- CCS6344 Group 23 - Member 2 (Pets & Appointments_Boarding) least-privilege grants
-- Replace <app_sql_login> with your VM's DB_USER from pawcare-local.env before running in SSMS
-- Do NOT commit your real VM login suffix, and never grant db_owner or sysadmin

USE PetClinicDB;
GO

GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.Pets TO [<app_sql_login>];
GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.Appointments_Boarding TO [<app_sql_login>];
GO
