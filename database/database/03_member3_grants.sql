-- CCS6344 Group 23 - Member 3 (Medical Records & Combined Invoicing)
-- Run as DBA (Windows Authentication) after 01_create_schema.sql and 02_seed_data.sql.
-- Replace [pawcare_app] with your VM's Flask SQL login if different (e.g. PawCareM1_xxxxx).

USE PetClinicDB;
GO

GRANT SELECT ON OBJECT::dbo.Pets TO [pawcare_app];
GRANT UPDATE ON OBJECT::dbo.Pets (VaccinationStatus, VaccinationExpiryDate) TO [pawcare_app];

GRANT SELECT ON OBJECT::dbo.Appointments_Boarding TO [pawcare_app];

GRANT SELECT, INSERT, UPDATE, DELETE ON OBJECT::dbo.Medical_Records TO [pawcare_app];

GRANT SELECT, INSERT ON OBJECT::dbo.Invoices TO [pawcare_app];
GRANT UPDATE ON OBJECT::dbo.Invoices (PaymentStatus) TO [pawcare_app];
GO