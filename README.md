# BIM Connect Server

Nền tảng CDE/BIM nội bộ cho công trình giao thông tại Việt Nam: upload IFC, xử lý bằng IfcOpenShell/IfcConvert, trích thuộc tính/quantity, xuất GLB để xem 3D, tra cứu theo GlobalId/pset và quản lý phiên bản. Tên tạm **BIM Connect Server**; chưa chốt thương hiệu.

Đây là bản **v0.1.0 (BIM Server Core)**. Chưa gồm: AI nhận diện cấu kiện, chấm điểm/nghiệm thu, LOD theo pháp lý VN, 4D/5D, giải ngân, BCF, clash, ISO 19650 chi tiết, GIS/VN-2000, camera, MCP Server, app Windows/Android, đọc RVT/DGN/Tekla.

## Luồng chính

```text
Upload IFC (IFC2x3/IFC4/IFC4.3)
  → worker/IfcOpenShell đọc element, GlobalId, pset, quantity
  → IfcConvert sang GLB
  → lưu gốc IFC/GLB/mapping trong BIM_DATA_DIR
  → xem 3D + bảng cấu kiện + chọn element để xem pset/quantity
```

Mỗi upload tạo một phiên bản (`family_id`/`is_current`), file gốc bất biến; hash được dùng để nhận diện trùng. Nếu GLB có ít mesh hơn element (component/void/kính), mapping 3D bị tắt và UI hiển thị cảnh báo; bảng cấu kiện vẫn dùng được.

## Đã kiểm chứng

- Dev Windows: FastAPI + SQLite + `USE_QUEUE=0`; upload/process nhiều file IFC mẫu.
- Bộ `IfcSampleFiles` 18 file (~214 MB): 18/18 upload/process thành công.
- 8/18 có mapping 1:1 complete; 10/18 có mesh < element nên `mapping_complete=false` và banner cảnh báo.
- `Ifc4.3_sample_wall.ifc` (IFC4X3) xử lý 2/2, mapping complete.
- Versioning: v1/v2 cùng family, v2 `is_current=true`, v1 `is_current=false`.
- Quantities: `Ifc2x3_SampleCastle` 3418/3714 element có quantity; `Ifc4_Revit_MEP` 2208; `Ifc2x3_Duplex_MEP` 0 vì file dùng Pset không Qto.
- UI: login, dashboard, dự án, tab Mô hình/Tài liệu, tạo/khóa tài khoản admin, upload/tạo thư mục/tải xuống tài liệu, 3D/federation, chọn element/pset.
- Web build: `npm run build` thành công; bundle ~750 kB (gzip ~201 kB), CSS ~8 kB.

Script/test: `scripts/probe_repo.py`, `scripts/test_repo_api.py`, `scripts/mapping_audit.py`; kết quả sample trong `testdata/`.

## Cấu trúc

```text
BIMInspectorServer/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI: auth, projects, models, elements, GLB, mapping, documents, admin
│   │   ├── models.py          # User, Project, ModelVersion, Element, Document
│   │   ├── ifc_processor.py   # IfcOpenShell + IfcConvert + bbox mapping
│   │   ├── worker.py          # inline/RQ worker
│   │   ├── auth.py            # PBKDF2 + JWT
│   │   ├── database.py
│   │   └── schemas.py
│   ├── requirements.txt
│   └── Dockerfile
├── web/                       # React + TS + Three.js, có dist build sẵn
├── seed/                      # IFC mẫu
├── testdata/                  # kết quả test/kịch bản (không kèm 214 MB gốc)
├── data/                      # IFC/GLB/mapping/DB dev (gitignore)
├── docker-compose.yml
├── .env.example / .env.omv.example
└── docs/Deployment.md
```

## Chạy nhanh bằng Docker (OMV/Linux)

```bash
cd BIMInspectorServer
cp .env.omv.example .env
# sửa POSTGRES_PASSWORD, SECRET_KEY, ADMIN_PASSWORD, BIM_DATA_DIR
docker compose config
docker compose build
docker compose up -d
# mở http://<OMV-IP>:8000
```

`BIM_DATA_DIR` là thư mục host cho IFC/GLB/tài liệu; `pgdata`/`redisdata` là volume. `BIM_UID/BIM_GID` mặc định 1000; nếu khác, sửa `.env` và quyền thư mục. `BIM_PORT` mặc định 8000.

Hướng dẫn chi tiết cho Portainer/OMV: `docs/Portainer-Compose.md` (biến, đường dẫn, backup, lỗi thường gặp).

Lưu ý: Compose/PostGIS/Redis/RQ trên OMV chưa được chạy end-to-end trên máy dev; xem `docs/Deployment.md` cho checklist backup/restore/lỗi thường gặp. Đừng mở cổng ra Internet trực tiếp; dùng reverse proxy/HTTPS hoặc VPN.

## Chạy local (Windows/dev)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd ..\web
npm install
npm run build
cd ..\backend
$env:DATA_DIR="..\data"
$env:USE_QUEUE="0"
$env:SECRET_KEY="dev-local-secret"
$env:IFCCONVERT="C:\Users\badun\.bimtools\ifcconvert\IfcConvert.exe"
uvicorn app.main:app --reload --port 8000
```

Mở `http://127.0.0.1:8000`. Demo admin: `admin@example.com` / `change-me` (nếu chưa đổi). `data/bim.db` là DB SQLite dev; production dùng PostgreSQL trong Compose.

Tạo IFC mẫu:

```powershell
python seed\make_sample.py
```

## API chính

Đa số endpoint cần `Authorization: Bearer <token>` từ `POST /api/auth/login`.

- Auth: `POST /api/auth/login`, `GET /api/auth/me`
- Users (admin): `GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}`
- Projects: `POST/GET /api/projects`, `GET /api/projects/{id}`
- Models: `POST /api/projects/{id}/models`, `GET /api/projects/{id}/models`, `GET /api/models/{id}`
- Elements: `GET /api/models/{id}/elements?search=&type=&limit=&offset=`
- GLB/mapping: `GET /api/models/{id}/glb`, `GET /api/models/{id}/mapping`
- Documents: `GET/POST /api/projects/{id}/documents`, `POST /api/projects/{id}/documents/folders`, `GET /api/documents/{id}/download`, `DELETE /api/documents/{id}`
- Health: `GET /api/health`

## Triển khai trên OMV

- Ưu tiên SSD cho PostgreSQL/containers/cache; HDD cho IFC gốc/GLB/tài liệu/lịch sử/backup.
- Giữ 15–20% trống ổ; theo dõi SMART; ưu tiên CMR/7200 RPM nếu mua ổ mới.
- Một ổ vật lý riêng cho BIM nếu Jellyfin/qBittorrent tranh I/O.
- Backup định kỳ: `pg_dump` + tar `BIM_DATA_DIR`; test restore.
- Đổi mật khẩu/secret ngay; không commit `.env`; giới hạn mạng/HTTPS.
- CPU/RAM là nút thắt khi xử lý IFC; HDD chủ yếu ảnh hưởng truy cập đồng thời/DB.

## Lộ trình tiếp theo

1. Nền tảng ổn định: mapping GlobalId chính xác, model lớn, backup/restore, metrics.
2. CDE: diff/phiên bản, khoá/owner, phân quyền theo dự án.
3. Cộng tác: BCF, comment/viewpoint, phân quyền chi tiết.
4. Kỹ thuật: clash, QTO/5D, IDS/BEP/LOD, GIS/VN-2000.
5. AI/MCP sau khi REST API ổn định.