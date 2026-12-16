# Cài đặt BIM Connect Server bằng Docker Compose trên Portainer (OMV)

Bản này áp dụng thông tin máy của bạn:

- SSD `sdb2` 81 GB: hệ thống/Docker, `pgdata`, `redisdata`.
- HDD `sda1` 10.9 TB (`/data`, `Storage_1/BIM_Data`, còn ~9 TB trống): IFC gốc, GLB, tài liệu.
- HDD `sdc1` 3.6 TB (~2.1 TB trống) và `sdd1` 931 GB (~258 GB trống): dùng cho backup/archived data, không đưa vào stack chính.
- Đường dẫn BIM đã dùng: `/srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data`.
- Cổng HTTP host: `8000` (nếu 8000 đang dùng, đổi `BIM_PORT`).
- UID/GID container: `1000:1000` (mặc định; kiểm tra `id` trên OMV nếu user khác).

> Ghi chú: bản dev Windows đã chạy với SQLite và `USE_QUEUE=0`; Compose/PostGIS/Redis/RQ trên OMV chưa được chạy end-to-end ở môi trường dev. Hãy chạy theo checklist cuối và thử backup/restore trước khi coi là stable.

## 1. Chuẩn bị trên OMV

Kiểm tra ổ/dung lượng/path:

```bash
blkid
df -h
id
```

Tạo thư mục dữ liệu BIM và cấp quyền cho UID/GID container (mặc định 1000:1000):

```bash
sudo mkdir -p /srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data
sudo chown -R 1000:1000 /srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data
```

Nếu `id` cho ra UID/GID khác 1000, sửa `BIM_UID`/`BIM_GID` trong biến môi trường và `chown` khớp. Container luôn ghi vào `/data`; `BIM_DATA_DIR` là đường dẫn host.

Đảm bảo Docker dùng `sdb2` cho `data-root` nếu bạn muốn `pgdata`/`redisdata` nằm trên SSD. Nếu Docker root đang ở ổ khác, kiểm tra `docker info | grep "Docker Root Dir"`; chỉ sửa `data-root` khi đã backup và hiểu ảnh hưởng lên các container/volume hiện có.

## 2. Đẩy mã nguồn lên GitHub

Zip nguồn gồm: `backend/`, `web/src`, `web/package.json`, `web/package-lock.json`, `web/index.html`, `docker-compose.yml`, `docs/`, `README.md`, `CHANGELOG.md`, `scripts/`, `seed/`, `testdata` kết quả test nhỏ. Zip **không** kèm `data/`, `node_modules/`, `.env`, `web/dist` (nếu dùng bản source-only) và không kèm `testdata/IfcSampleFiles` (214 MB).

Trên máy dev (nếu đã có git):

```bash
cd /path/to/extract
git init
git add .
git commit -m "BIM Connect Server v0.1.0"
git branch -M main
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
```

Hoặc upload thư mục lên GitHub web. Kiểm tra `.gitignore` đã có `data/`, `node_modules/`, `.env`, `dist/`; tuyệt đối không commit `.env` thật.

Nếu repo private, Portainer cần credential/deploy key; nếu không muốn private, dùng repo internal hoặc SSH deploy key.

## 3. Tạo Stack trên Portainer

1. Mở Portainer → **Stacks** → **Add stack**.
2. Name: `bim-connect`.
3. Build method: **Repository** (nếu repo đã push) — chọn repository, branch `main`, Compose path `docker-compose.yml`.
   - Nếu Portainer không truy cập được GitHub private, dùng SSH deploy key hoặc clone repo trên OMV rồi chạy `docker compose` trực tiếp (mục 6).
   - Có thể dùng **Web editor** dán compose, nhưng build image từ source cần repository/build context; với lần đầu nên dùng Repository mode.
4. **Environment variables**: thêm toàn bộ biến dưới đây (Portainer sẽ truyền vào compose; compose dùng `${...}`).

### Bảng biến đề xuất

| Biến | Giá trị đề xuất | Ghi chú |
|---|---|---|
| `POSTGRES_DB` | `bim` | Tên database |
| `POSTGRES_USER` | `bim` | User PostgreSQL |
| `POSTGRES_PASSWORD` | chuỗi ngẫu nhiên dài, ví dụ 32+ ký tự | Bắt buộc; không dùng mặc định. Nếu có `@ : / #` thì nên dùng chuỗi alphanumeric hoặc URL-encode vì nằm trong `DATABASE_URL` |
| `SECRET_KEY` | chuỗi ngẫu nhiên ≥32 ký tự | Chữ ký JWT; không commit |
| `ADMIN_EMAIL` | `admin@example.com` | Đổi theo real email |
| `ADMIN_PASSWORD` | mật khẩu admin mạnh | Đổi ngay sau login |
| `BIM_DATA_DIR` | `/srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data` | Đường dẫn host trên OMV; container mount thành `/data` |
| `BIM_PORT` | `8000` | Cổng host; nếu 8000 bận đổi ví dụ `8010` |
| `BIM_IMAGE` | `bim-connect-server:0.1.0` | Tag image build |
| `BIM_UID` | `1000` | UID container/host |
| `BIM_GID` | `1000` | GID container/host |
| `IFCCONVERT_VERSION` | `0.9.0post1` | Bản IfcConvert trong Docker build |
| `REDIS_DB` | `0` | Redis DB index |
| `TZ` | `Asia/Ho_Chi_Minh` | Múi giờ |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Thời hạn token |
| `MAX_UPLOAD_MB` | `2048` | Tăng nếu model >2 GB; theo dõi RAM/disk |

Ví dụ dán nhanh vào Environment variables (thay các dấu `<...>`):

```text
POSTGRES_DB=bim
POSTGRES_USER=bim
POSTGRES_PASSWORD=<dat-password-ngau-nhien-long>
SECRET_KEY=<secret-ngau-nhien-tro-32-ky-tu>
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=<mat-khau-admin-manh>
BIM_DATA_DIR=/srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data
BIM_PORT=8000
BIM_IMAGE=bim-connect-server:0.1.0
BIM_UID=1000
BIM_GID=1000
IFCCONVERT_VERSION=0.9.0post1
REDIS_DB=0
TZ=Asia/Ho_Chi_Minh
ACCESS_TOKEN_EXPIRE_MINUTES=60
MAX_UPLOAD_MB=2048
```

Lưu ý: không đặt `BIM_DATA_DIR` là đường dẫn tương đối trong stack OMV; dùng absolute path. Nếu Portainer/Stack không tự nạp `.env`, đừng dựa vào `.env` trong repo; dùng Environment variables của stack hoặc mount file env đúng cách.

## 4. Deploy và kiểm tra

Nhấn **Deploy** trên Portainer. Chờ:

- `db` healthy (PostgreSQL/PostGIS)
- `redis` healthy
- `api` và `worker` running

Kiểm tra nhanh:

- Portainer → Stack `bim-connect` → **Containers**: 4 container running, `db`/`redis` healthy.
- Logs: `api`/`worker` không lỗi khởi động.
- Trên OMV (nếu có shell):

```bash
docker compose -p bim-connect ps
curl -f http://127.0.0.1:8000/api/health
```

Mở `http://<OMV-IP>:8000`, đăng nhập `ADMIN_EMAIL`/`ADMIN_PASSWORD`. Sau đó:

1. Tạo dự án.
2. Upload một file IFC nhỏ.
3. Chờ `ready`; mở 3D, chọn element, xem pset/quantity.
4. Vào tab Tài liệu, tạo thư mục, upload/tải xuống một file.

Nếu 8000 đã dùng: đổi `BIM_PORT=8010`, deploy lại, mở `http://<OMV-IP>:8010`.

## 5. Sao lưu / khôi phục

Backup DB (nên định kỳ, trước khi nâng cấp):

```bash
docker compose exec -T db pg_dump -U bim -d bim -Fc > ~/bim-backups/bim-$(date +%F-%H%M).dump
```

Backup dữ liệu BIM (IFC/GLB/tài liệu) — nên stop `api`/`worker` hoặc chấp nhận cửa sổ nhỏ:

```bash
sudo tar -czf ~/bim-backups/bim-data-$(date +%F).tar.gz \
  /srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data
```

Backup volume Postgres/Redis nếu cần nguyên trạng (thay `<project>_pgdata` theo tên volume thực tế):

```bash
docker run --rm -v <project>_pgdata:/data -v ~/bim-backups:/backup \
  alpine tar -czf /backup/pgdata-$(date +%F).tar.gz -C /data .
```

Restore DB:

```bash
docker compose down
docker compose up -d db
docker compose exec -T db pg_restore -U bim -d bim --clean --if-exists < ~/bim-backups/bim-XXXX.dump
docker compose up -d
```

Restore data: dừng `api`/`worker`, giải nén tar về đúng `BIM_DATA_DIR`, kiểm tra `chown 1000:1000`, start lại. Nên test restore định kỳ.

## 6. Nâng cấp / rollback

- Backup `.env`/biến stack, `BIM_DATA_DIR`, DB trước khi nâng cấp.
- Push code mới lên GitHub → Portainer stack → **Re-pull/Deploy** (hoặc `docker compose up -d --build` nếu chạy trực tiếp).
- Nếu đổi tag image, cập nhật `BIM_IMAGE`; nếu build từ source, giữ `BIM_IMAGE` để commit tag mới.
- Rollback: trỏ `BIM_IMAGE`/tag cũ, deploy lại; restore DB/data nếu schema/ dữ liệu thay đổi.

## 7. Lỗi thường gặp

- `port is already allocated`: đổi `BIM_PORT` (và cập nhật URL).
- `permission denied` khi ghi `/data`: kiểm tra `BIM_DATA_DIR`, `BIM_UID/BIM_GID`, `chown`; thư mục phải writable bởi UID container.
- `set POSTGRES_PASSWORD in .env` / `set SECRET_KEY...`: thiếu biến trong Portainer Environment variables.
- `IfcConvert` lỗi khi build/run: kiểm tra `IFCCONVERT_VERSION`, network khi build, file IFC hợp lệ.
- Model `ready` nhưng `mapping_complete=false`: mesh GLB ít hơn element (component/void/kính); UI vẫn xem bảng, 3D có thể không map chính xác. Không phải lỗi server.
- `POSTGRES_PASSWORD` chứa ký tự đặc biệt: `DATABASE_URL` có thể lỗi; dùng chuỗi alphanumeric hoặc URL-encode đúng.
- Disk đầy: kiểm tra `df -h`; BIM_Data trên `sda1`, pgdata/redisdata trên Docker root/`sdb2`; giữ 15–20% trống.
- Đừng mở 8000 ra Internet trực tiếp; dùng reverse proxy + HTTPS hoặc WireGuard/Tailscale, và bảo vệ Portainer.

## 8. Checklist trước khi coi là stable

- [ ] 4 container running, `db`/`redis` healthy.
- [ ] Login admin được; đổi `ADMIN_PASSWORD`.
- [ ] Upload IFC → `ready`; mở 3D/chọn element/pset.
- [ ] Upload/tạo thư mục/tải xuống tài liệu.
- [ ] Backup DB + `BIM_DATA_DIR`; restore thử thành công.
- [ ] Kiểm tra dung lượng trống `sda1`/`sdb2`; SMART/phân vùng.
- [ ] Không có `.env`/data thật trong repo GitHub.