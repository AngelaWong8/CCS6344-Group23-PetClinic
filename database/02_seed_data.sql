USE PetClinicDB;
GO

SET NOCOUNT ON;

-- 1. Users (6 dummy accounts covering all 5 roles; PBKDF2-HMAC-SHA512, 220,000 iterations)
INSERT INTO dbo.Users (Username, PasswordHash, Salt, Role, AccountStatus, LastLogin) VALUES
('admin_demo', 0xDF91E577B3943FB00ED9ED1C231189773718C0305E2FADE4BB45C361F9FB1570EDC00F144F0B079CCA66A6488EA79399700F7431845805DAC80ACD3B1A98109E, 'e5f89ea142adb9fc65ec2eeec0bb3fb4', 'Administrator',  'Active', NULL),
('vet_demo',   0x7172D85E1D4C2496ABB6C6B106301381F14A9A1B3D36EA83EAD1119E38DD6FCF17C6C0B34EF1D233656A8919369BD5B71FB02703C1A963D923A806F7FAD5E3EB, '74c7dd54984a6a08bea1e0f86f34a2a5', 'Veterinarian',   'Active', NULL),
('recep_demo', 0xA444BB7D7645BB63AC8302ACC596E204AEC42BDBC98FE258F32BE19BB00504435E9BC3B1F1B16FE94B701ABF2F661E3B2ADE0C8560564D4403CF321FDF528CB8, '4c250c3c77d0b57a27b91accde04833d', 'Receptionist',   'Active', NULL),
('board_demo', 0x629B993DD029AFAB1CF7579BD3E85824B63CF06A698814F80D47A8C394455A0F4F5BECF61EEEE5B2007309193D9BBCAF64600D3A93BB01BA498B08017ACF91E5, 'a441141adfca413215151705b602b9bf', 'Boarding Staff', 'Active', NULL),
('owner_ali',  0x3BE479A85974DCF3E002A6D47419FED374DCDD00AD945003827F180ACF07383C19999A4E386AAE7DCD98E70F2CE28090A1F6E8C13196491303A3CA2467903E8E, '5e075a4bb0e81d1f296826a33d7782e4', 'Pet Owner',      'Active', NULL),
('owner_mei',  0x1CC55545FDD0390B9A19874211204DEEDAE82405F256C7269B59538062B7CD461B15377B8588869D9E5CF8EBF35AC7D3233A6AAFD6B60601D8BFE04A301F1E9E, 'c73ead4667a1b8eee3d022238595747f', 'Pet Owner',      'Active', NULL);

-- 2. Owners (fictional PDPA test data)
INSERT INTO dbo.Owners (UserID, FullName, IC_PassportNo, PhoneNo, Email, HomeAddress) VALUES
(5, N'Ali bin Demo',  '900101-14-0001', '012-0000101', 'ali.demo@example.com', 'No. 10, Jalan Demo 1, 63000 Cyberjaya, Selangor'),
(6, N'Mei Ling Demo', '920512-10-0002', '012-0000202', 'mei.demo@example.com', 'No. 22, Jalan Demo 2, 47500 Subang Jaya, Selangor');

-- 3. Pets (Valid, Expired, and Pending vaccinations for boarding gate testing)
INSERT INTO dbo.Pets (OwnerID, PetName, Species, Breed, Age, VaccinationStatus, VaccinationExpiryDate, Allergies) VALUES
(1, N'Mochi', 'Cat',    'British Shorthair', 3, 'Valid',   '2027-06-30', N'None'),
(1, N'Buddy', 'Dog',    'Golden Retriever',  5, 'Expired', '2026-08-15', N'Chicken'),
(2, N'Luna',  'Cat',    'Ragdoll',           2, 'Valid',   '2027-09-01', N'Penicillin'),
(2, N'Coco',  'Rabbit', 'Holland Lop',       1, 'Pending', NULL,         N'None');

-- 4. Appointments_Boarding (mix of Boarding & Consultation; K-01 active for overlap testing)
INSERT INTO dbo.Appointments_Boarding (PetID, ServiceType, StartDateTime, EndDateTime, KennelNo, BookingStatus) VALUES
(1, 'Boarding',     '2026-12-30 09:00:00', '2027-01-02 12:00:00', 'K-01', 'Scheduled'),
(1, 'Consultation', '2026-12-20 10:30:00', '2026-12-20 11:00:00', NULL,   'Completed'),
(3, 'Boarding',     '2026-12-22 10:00:00', '2026-12-24 12:00:00', 'K-02', 'Completed'),
(2, 'Consultation', '2027-01-03 14:00:00', '2027-01-03 14:30:00', NULL,   'Scheduled');

-- 5. Medical_Records
INSERT INTO dbo.Medical_Records (PetID, VetUserID, VisitDate, Diagnosis, Prescription, TreatmentFee) VALUES
(1, 2, '2026-12-20', N'Annual wellness checkup and rabies booster', N'Rabies vaccine 1 mL SC', 120.00),
(3, 2, '2026-12-22', N'Mild ear irritation prior to boarding',      N'Ear drops 2 drops BID x 7 days', 85.00);

-- 6. Invoices (shows boarding-only NULL RecordID, clinic-only, and combined billing)
INSERT INTO dbo.Invoices (BookingID, RecordID, OwnerID, ClinicFee, BoardingFee, TotalAmount, PaymentStatus, IssuedDate) VALUES
(1, NULL, 1,   0.00, 150.00, 150.00, 'Unpaid', '2026-12-29'),
(2, 1,    1, 120.00,   0.00, 120.00, 'Paid',   '2026-12-20'),
(3, 2,    2,  85.00, 100.00, 185.00, 'Paid',   '2026-12-24');
GO

-- Quick verification counts
SELECT 'Users' AS TableName, COUNT(*) AS RowCnt FROM dbo.Users
UNION ALL SELECT 'Owners', COUNT(*) FROM dbo.Owners
UNION ALL SELECT 'Pets', COUNT(*) FROM dbo.Pets
UNION ALL SELECT 'Appointments_Boarding', COUNT(*) FROM dbo.Appointments_Boarding
UNION ALL SELECT 'Medical_Records', COUNT(*) FROM dbo.Medical_Records
UNION ALL SELECT 'Invoices', COUNT(*) FROM dbo.Invoices;
GO