-- ============================================================================
-- ĐỒ ÁN TỐT NGHIỆP: NGHIÊN CỨU ỨNG DỤNG IOT TRONG GIÁM SÁT BẢO QUẢN
--                   VÀ QUẢN LÝ KHO TRÁI CÂY TÍCH HỢP AI (FRUITFRESH)
-- Sinh viên thực hiện : Nguyễn Hoàng Tiến Đạt - MSSV: 1150080011
-- Lớp                 : 11_ĐH_CNPM1 (Trường ĐH Tài nguyên & Môi trường TP.HCM)
-- Hệ quản trị CSDL    : Microsoft SQL Server
-- ============================================================================

-- Bước 1: Chạy đoạn lệnh này trong SQL Server Management Studio (SSMS)
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'FruitWarehouseDB')
BEGIN
    CREATE DATABASE [FruitWarehouseDB];
    PRINT N'Đã tạo thành công cơ sở dữ liệu FruitWarehouseDB!';
END
ELSE
BEGIN
    PRINT N'Cơ sở dữ liệu FruitWarehouseDB đã tồn tại.';
END
GO

-- Bước 2: Sau khi tạo Database, chạy 2 lệnh Django sau tại thư mục fruit_warehouse:
--   python manage.py migrate
--   python manage.py seed_data
-- (Hệ thống sẽ tự động khởi tạo toàn bộ 15 bảng chuẩn 3NF, 5 tài khoản mẫu,
--  3 buồng kho lạnh A1/B1/C1, sản phẩm trái cây và các lô hàng mã QR mẫu.)
