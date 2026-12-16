# Changelog

## v0.1.0 — BIM Server Core

### Đã thêm

- Upload IFC2x3/IFC4/IFC4.3; hàng đợi inline hoặc RQ/Redis; xử lý bằng IfcOpenShell + IfcConvert.
- Trích element, GlobalId, type, name, tag, pset; quantity qua `IfcElementQuantity`/quan hệ properties.
- Xuất GLB; mapping node GLB → element bằng bbox 1:1 (Hungarian ≤1200, greedy/grid cho lớn); `mapping_complete` chỉ bật khi đủ cặp.
- Web React/TS/Three.js: login, dashboard, dự án, tab Mô hình/Tài liệu, 3D, tìm/filter, chọn element, xem pset/quantity, liên hợp nhiều mô hình.
- Tài liệu: upload PDF/DWG/IFC/ảnh, tạo thư mục, tải xuống, tìm.
- Admin: tạo tài khoản, khóa/mở khóa, quản lý người dùng.
- Phiên bản: family/is_current/reused; upload trùng hash vẫn tạo bản mới hiện tại.
- Docker Compose 4 service: PostGIS/Postgres, Redis, API, worker; healthcheck, resource limits, restart policy.
- `.env.omv.example` và `docs/Deployment.md` cho OMV, phân vùng SSD/HDD, backup/restore.

### Sửa lỗi

- Sửa toán tử ma trận bbox và trục Y-up của GLB để mapping không còn lệch/lệch trục.
- Thay nối theo thứ tự bằng ghép bbox 1:1; không khớp thì tắt mapping thay vì đoán.
- Sửa quantity để đọc `IfcElementQuantity` và fallback `RelatingProperty`/`HasQuantities`.
- Sửa UI tái xuất danh sách tài liệu sau upload/tạo thư mục (`docRefresh`).
- Sửa TypeScript của Viewer với `Promise.allSettled` (bỏ type predicate sai).
- Thêm banner cảnh báo mapping incomplete; dashboard hiển thị số dự án/elements.
- Docker: UID/GID 1000, healthcheck api, `mem_limit`/`cpus`, Redis appendonly/volume, `.env` có tham số mới.

### Ghi chú

- Mapping 1:1 có thể nhầm khi cấu kiện trùng vị trí/không có mesh; nên test model thật.
- Hiệu năng xử lý phụ thuộc CPU/RAM và model; chưa đo trên G4400/HDD.
- Compose/PostGIS/Redis/RQ chưa chạy end-to-end trên máy dev; cần test trên OMV.