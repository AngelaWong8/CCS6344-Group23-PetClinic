-- CCS6344 Group 23 - PawCare Veterinary Clinic & Boarding Centre
-- Target DBMS: Microsoft SQL Server 2022 Developer Edition (NOT Express)
-- Creates PetClinicDB (6 tables, 46 columns matching Table 4.2.1)

IF DB_ID(N'PetClinicDB') IS NULL
BEGIN
    CREATE DATABASE PetClinicDB;
END
GO

USE PetClinicDB;
GO

-- Drop tables in child-to-parent order if resetting dev database
DROP TABLE IF EXISTS dbo.Invoices;
DROP TABLE IF EXISTS dbo.Medical_Records;
DROP TABLE IF EXISTS dbo.Appointments_Boarding;
DROP TABLE IF EXISTS dbo.Pets;
DROP TABLE IF EXISTS dbo.Owners;
DROP TABLE IF EXISTS dbo.Users;
GO

-- 1. Users (7 columns)
CREATE TABLE dbo.Users (
    UserID        INT           IDENTITY(1,1) NOT NULL,
    Username      VARCHAR(50)   NOT NULL,
    PasswordHash  VARBINARY(64) NOT NULL, -- 64-byte PBKDF2-HMAC-SHA512 hash
    Salt          VARCHAR(32)   NOT NULL, -- 16-byte random salt (hex)
    Role          VARCHAR(20)   NOT NULL,
    AccountStatus VARCHAR(15)   NOT NULL CONSTRAINT DF_Users_AccountStatus DEFAULT ('Active'),
    LastLogin     DATETIME2     NULL,

    CONSTRAINT PK_Users PRIMARY KEY (UserID),
    CONSTRAINT UQ_Users_Username UNIQUE (Username),
    CONSTRAINT CK_Users_Role CHECK (
        Role IN ('Pet Owner', 'Receptionist', 'Veterinarian', 'Boarding Staff', 'Administrator')
    ),
    CONSTRAINT CK_Users_AccountStatus CHECK (
        AccountStatus IN ('Active', 'Locked', 'Disabled')
    )
);
GO

-- 2. Owners (7 columns) - RLS scope on OwnerID
-- PII columns kept as VARCHAR/NVARCHAR for DDM + TDE (confirm with M3 if ENCRYPTBYKEY added)
CREATE TABLE dbo.Owners (
    OwnerID       INT           IDENTITY(1,1) NOT NULL,
    UserID        INT           NOT NULL,
    FullName      NVARCHAR(100) NOT NULL,
    IC_PassportNo VARCHAR(20)   NOT NULL,
    PhoneNo       VARCHAR(20)   NOT NULL,
    Email         VARCHAR(100)  NOT NULL,
    HomeAddress   NVARCHAR(255) NOT NULL,

    CONSTRAINT PK_Owners PRIMARY KEY (OwnerID),
    CONSTRAINT UQ_Owners_UserID UNIQUE (UserID),
    CONSTRAINT FK_Owners_Users FOREIGN KEY (UserID) REFERENCES dbo.Users(UserID)
);
GO

-- 3. Pets (9 columns) - RLS scope on OwnerID
CREATE TABLE dbo.Pets (
    PetID                 INT           IDENTITY(1,1) NOT NULL,
    OwnerID               INT           NOT NULL,
    PetName               NVARCHAR(50)  NOT NULL,
    Species               VARCHAR(30)   NOT NULL,
    Breed                 VARCHAR(50)   NULL,
    Age                   INT           NULL,
    VaccinationStatus     VARCHAR(20)   NOT NULL,
    VaccinationExpiryDate DATE          NULL,
    Allergies             NVARCHAR(200) NULL,

    CONSTRAINT PK_Pets PRIMARY KEY (PetID),
    CONSTRAINT FK_Pets_Owners FOREIGN KEY (OwnerID) REFERENCES dbo.Owners(OwnerID),
    CONSTRAINT CK_Pets_Age CHECK (Age IS NULL OR Age >= 0),
    CONSTRAINT CK_Pets_VaccinationStatus CHECK (
        VaccinationStatus IN ('Valid', 'Expired', 'Pending')
    )
);
GO

-- 4. Appointments_Boarding (7 columns)
CREATE TABLE dbo.Appointments_Boarding (
    BookingID     INT         IDENTITY(1,1) NOT NULL,
    PetID         INT         NOT NULL,
    ServiceType   VARCHAR(20) NOT NULL,
    StartDateTime DATETIME2   NOT NULL,
    EndDateTime   DATETIME2   NULL,
    KennelNo      VARCHAR(10) NULL,
    BookingStatus VARCHAR(20) NOT NULL CONSTRAINT DF_Bookings_Status DEFAULT ('Scheduled'),

    CONSTRAINT PK_Appointments_Boarding PRIMARY KEY (BookingID),
    CONSTRAINT FK_Bookings_Pets FOREIGN KEY (PetID) REFERENCES dbo.Pets(PetID),
    CONSTRAINT CK_Bookings_ServiceType CHECK (
        ServiceType IN ('Consultation', 'Boarding')
    ),
    CONSTRAINT CK_Bookings_Status CHECK (
        BookingStatus IN ('Scheduled', 'Checked-In', 'Completed', 'Cancelled')
    ),
    CONSTRAINT CK_Bookings_Dates CHECK (
        EndDateTime IS NULL OR EndDateTime >= StartDateTime
    )
);
GO

-- 5. Medical_Records (7 columns) - Restricted to Vet via RBAC
CREATE TABLE dbo.Medical_Records (
    RecordID     INT           IDENTITY(1,1) NOT NULL,
    PetID        INT           NOT NULL,
    VetUserID    INT           NOT NULL,
    VisitDate    DATE          NOT NULL,
    Diagnosis    NVARCHAR(255) NOT NULL,
    Prescription NVARCHAR(255) NOT NULL,
    TreatmentFee DECIMAL(10,2) NOT NULL,

    CONSTRAINT PK_Medical_Records PRIMARY KEY (RecordID),
    CONSTRAINT FK_MedicalRecords_Pets FOREIGN KEY (PetID) REFERENCES dbo.Pets(PetID),
    CONSTRAINT FK_MedicalRecords_VetUsers FOREIGN KEY (VetUserID) REFERENCES dbo.Users(UserID),
    CONSTRAINT CK_MedicalRecords_TreatmentFee CHECK (TreatmentFee >= 0)
);
GO

-- 6. Invoices (9 columns) - RLS scope on OwnerID
CREATE TABLE dbo.Invoices (
    InvoiceID     INT           IDENTITY(1,1) NOT NULL,
    BookingID     INT           NOT NULL,
    RecordID      INT           NULL,
    OwnerID       INT           NOT NULL,
    ClinicFee     DECIMAL(10,2) NOT NULL CONSTRAINT DF_Invoices_ClinicFee DEFAULT (0.00),
    BoardingFee   DECIMAL(10,2) NOT NULL CONSTRAINT DF_Invoices_BoardingFee DEFAULT (0.00),
    TotalAmount   DECIMAL(10,2) NOT NULL,
    PaymentStatus VARCHAR(15)   NOT NULL CONSTRAINT DF_Invoices_PaymentStatus DEFAULT ('Unpaid'),
    IssuedDate    DATE          NOT NULL CONSTRAINT DF_Invoices_IssuedDate DEFAULT (CAST(GETDATE() AS DATE)),

    CONSTRAINT PK_Invoices PRIMARY KEY (InvoiceID),
    CONSTRAINT UQ_Invoices_BookingID UNIQUE (BookingID),
    CONSTRAINT FK_Invoices_Bookings FOREIGN KEY (BookingID) REFERENCES dbo.Appointments_Boarding(BookingID),
    CONSTRAINT FK_Invoices_MedicalRecords FOREIGN KEY (RecordID) REFERENCES dbo.Medical_Records(RecordID),
    CONSTRAINT FK_Invoices_Owners FOREIGN KEY (OwnerID) REFERENCES dbo.Owners(OwnerID),
    CONSTRAINT CK_Invoices_TotalAmount CHECK (TotalAmount >= 0),
    CONSTRAINT CK_Invoices_PaymentStatus CHECK (PaymentStatus IN ('Unpaid', 'Paid'))
);
GO

-- Filtered unique index so multiple boarding-only invoices can have RecordID = NULL
CREATE UNIQUE INDEX UQ_Invoices_RecordID_NotNull
ON dbo.Invoices (RecordID)
WHERE RecordID IS NOT NULL;
GO