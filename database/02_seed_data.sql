USE PetClinicDB;
GO

SET NOCOUNT ON;

-- 1. Users (6 dummy accounts covering all 5 roles; 2 Pet Owners for RLS testing)
INSERT INTO dbo.Users (Username, PasswordHash, Salt, Role, AccountStatus, LastLogin) VALUES
('admin_demo', 0xA6593149A5A57FB224CD674FB188244AD42A70F49AF22257B8AAAA351D60CDCF9BBC668540E23850A0A36D1C3563C80AC04AAD78FE5F0C365B03AFDB8666C18C, 'e5f89ea142adb9fc65ec2eeec0bb3fb4', 'Administrator',  'Active', NULL),
('vet_demo',   0xFF998DF2FB2E1AF955706C225685C04627384FDA03CC92A70A155C5D87A30B5E642BF8A86484C2CEBC2BC8A8C04B0A467E88E5204FDE2A08439639082F86E796, '74c7dd54984a6a08bea1e0f86f34a2a5', 'Veterinarian',   'Active', NULL),
('recep_demo', 0x53EE577C96D58CE1A69289F33DC92630029D93EFDEAA5CD5E98DA4DD0D17ACE63676C9BF2B04D82139AD6FAD6C7E5A44674BCEDAED285AE01565A4C98AF043CD, '4c250c3c77d0b57a27b91accde04833d', 'Receptionist',   'Active', NULL),
('board_demo', 0x308A77AB623692E1E87D5CBC3626E60F90A556B3D08EA31B83EB5081EFC27FD46D8B4EC353F607F859FD244F9CF8D6E24C4950DD2625242237FEF05240A83F81, 'a441141adfca413215151705b602b9bf', 'Boarding Staff', 'Active', NULL),
('owner_ali',  0x64B52B3BB762DEED9480535DDFF1D9345EE5B483D5D68218013EE98677F1A0AAF469A6E5DD4340F302B9061196FE66DB28F1ED44B3940DE66AF4C709CECCFD58, '5e075a4bb0e81d1f296826a33d7782e4', 'Pet Owner',      'Active', NULL),
('owner_mei',  0xAE3FDEA759ED404132EA0BB960793FC70513BB8E2749E0CB1F4D93A6BD0971DAE947A71BC11E5436BA3907AA4EAFBCEB4D9FF2B2AD51E8256B9A99502843F098, 'c73ead4667a1b8eee3d022238595747f', 'Pet Owner',      'Active', NULL);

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