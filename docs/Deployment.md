# Triển khai BIM Connect Server trên OMV

Bản này cho stack Docker Compose 4 service: `db` (PostgreSQL/PostGIS), `redis`, `api` (FastAPI), `worker` (xử lý IFC/GLB). Web nằm trong image `api`, serve tại `http://<server>:<BIM_PORT>`.

> Ghi chú: bản dev trên Windows đã chạy với SQLite và `USE_QUEUE=0`; Compose/PostGIS/Redis/RQ trên OMV chưa được chạy end-to-end ở môi trường này. Kịch bản dưới đây là hướng triển khai; hãy test lại trên OMV trước khi coi là stable.

## 1. Yêu cầu

- OMV/Docker: Docker Engine + Docker Compose plugin (hoặc Portainer Compose).
- RAM tối thiểu 16 GB, khuyến nghị 32 GB khi xử lý model lớn.
- Ổ SSD 256–512 GB cho PostgreSQL/containers/cache; ổ HDD lớn cho IFC gốc/GLB/hồ sơ/lịch sử.
- Dung lượng trống: tối thiểu 20% ổ làm việc; BIM có thể tăng nhanh.
- Mạng LAN 1 Gbps nếu muốn tải model nhanh; một ổ vật lý riêng cho BIM nếu Jellyfin/qBittorrent dùng chung HDD.

Thứ tự ưu tiên nâng cấp: CPU → RAM → SSD. IFC processing chủ yếu CPU-bound; HDD không phải nút thắt chính khi đọc tuần tự, nhưng truy cập đồng thời/DB sẽ chậm hơn.

## 2. Chuẩn bị ổ và thư mục dữ liệu

Trên OMV, kiểm tra UUID/dung lượng:

```bash
blkid
df -h
```

Ví dụ `BIM_DATA_DIR` là:

```text
/srv/dev-disk-by-uuid-bd60304a-eca6-4e63-a60c-37d10f5500ec/Storage_1/BIM_Data
```

Tạo thư mục và cấp quyền cho UID/GID container (mặc định 1000:1000):

```bash
sudo mkdir -p /srv/dev-disk-by-uuid-.../Storage_1/BIM_Data
sudo chown -R 1000:1000 /srv/dev-disk-by-uuid-.../Storage_1/BIM_Data
```

Nếu user Docker/OMV không phải 1000, đặt `BIM_UID`/`BIM_GID` trong `.env` cho khớp. Container luôn ghi vào `/data`; `BIM_DATA_DIR` là đường dẫn host.

## 3. Copy project và cấu hình

```bash
cd /path/to/BIMInspectorServer
cp .env.omv.example .env
nano .env
```

Các giá trị bắt buộc:

```text
POSTGRES_DB=bim
POSTGRES_USER=bim
POSTGRES_PASSWORD=<chuỗi ngẫu nhiên dài>
SECRET_KEY=<chuỗi ngẫu nhiên dài >=32 ký tự>
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=<mat-khau-moc-nhat>
BIM_DATA_DIR=/srv/.../BIM_Data
BIM_PORT=8000
```

`BIM_IMAGE=mặc định bim-connect-server:0.1.0`; nếu build image với tag khác, sửa cả `.env` và `docker compose` commands. `IFCCONVERT_VERSION=0.9.0post1` là bản đã dùng trên dev.

Kiểm tra compose file trước khi chạy:

```bash
docker compose config
```

## 4. Build và khởi động

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f api worker
```

Mở:

```text
http://<OMV-IP>:8000
```

Đăng nhập bằng `ADMIN_EMAIL`/`ADMIN_PASSWORD` trong `.env`. Đổi mật khẩu admin và `SECRET_KEY` ngay sau khi triển khai nếu dùng giá trị mẫu.

Lệnh hữu ích:

```bash
docker compose restart api
docker compose up -d --build
docker compose down            # giữ volume/pgdata
docker compose down -v         # XÓA database/volume — dùng cẩn thận
```

Thứ tự khởi động: `db` healthy → `redis` healthy → `api`/`worker` depend trên cả hai. `api` healthcheck gọi `/api/health`.

## 5. Lưu trữ phân tầng

- `pgdata` volume: PostgreSQL/PostGIS — nên trên SSD.
- `redisdata` volume: queue/cache — SSD.
- `BIM_DATA_DIR` (container `/data`): IFC gốc, GLB, `mapping.json`, tài liệu, file tạm — có thể trên HDD; model thường xuyên xem có thể copy/cache lên SSD ở lớp ứng dụng.
- Containers/images: SSD/nhà chung của Docker.

`BIM_DATA_DIR` là thư mục chính cho file gốc/GLB/tài liệu; không đưa `pgdata` vào thư mục này. Nếu `BIM_DATA_DIR` là HDD 7200 RPM, đọc tuần tự IFC/GLB thường ổn với LAN 1 Gbps, nhưng nhiều tác vụ đồng thời sẽ làm đầu đọc hay di chuyển; ổ riêng giúp ổn định hơn.

## 6. Backup / restore

Backup DB:

```bash
mkdir -p ~/bim-backups
docker compose exec -T db pg_dump -U bim -d bim -Fc > ~/bim-backups/bim-$(date +%F-%H%M).dump
```

Backup file/GLB/tài liệu (nên stop `api`/`worker` hoặc chấp nhận cửa sổ nhỏ):

```bash
tar -czf ~/bim-backups/data-$(date +%F).tar.gz -C "$(dirname "$BIM_DATA_DIR")" "$(basename "$BIM_DATA_DIR")"
```

Backup volume Postgres (nếu muốn nguyên trạng):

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

Restore file data: dừng `api`/`worker`, giải nén tar về đúng `BIM_DATA_DIR`, kiểm tra quyền 1000:1000, rồi start lại.

Nên test restore định kỳ; backup không restore được là chưa có backup.

## 7. Nâng cấp / rollback

- Luôn backup `.env`, `BIM_DATA_DIR`, DB trước khi đổi image/code.
- Nâng cấp: `git pull`/copy source mới → `docker compose build` → `docker compose up -d`.
- Nếu image tag cũ: `docker compose pull`/trỏ `BIM_IMAGE` về tag cũ, rồi `docker compose up -d`.
- Migration DB hiện đơn giản (tạo bảng/field); trước khi release lớn nên dump DB.
- Giữ release zip/`CHANGELOG.md` để so sánh.

## 8. Bảo mật

- Không mở 8000 ra Internet trực tiếp. Dùng reverse proxy + HTTPS, hoặc WireGuard/Tailscale.
- Đổi `ADMIN_PASSWORD`, `SECRET_KEY`, `POSTGRES_PASSWORD`.
- Tạo user thường trong UI admin; chỉ admin quản lý tài khoản.
- `MAX_UPLOAD_MB` giới hạn kích thước; bắt đầu 2048 MB và tăng theo dung lượng/RAM.
- Nếu chia sẻ nội bộ, giới hạn IP/mạng và theo dõi log.

## 9. Lỗi thường gặp

- `port is already allocated`: đổi `BIM_PORT`, hoặc stop service cũ trên cổng đó.
- `permission denied` khi ghi `/data`: kiểm tra `BIM_DATA_DIR`, `BIM_UID/BIM_GID`, `chown`.
- `POSTGRES_PASSWORD`/secret thiếu: compose báo `set ... in .env`; tạo `.env` từ `.env.omv.example`.
- `IfcConvert` lỗi/không tìm thấy: kiểm tra build arg `IFCCONVERT_VERSION`, image, và file IFC có hợp lệ.
- Model `ready` nhưng `mapping_complete=false`: số mesh GLB không khớp element (component/void/opening); UI vẫn xem bảng và cảnh báo, 3D có thể không map chính xác.
- CPU/RAM đầy: giảm `mem_limit`/`cpus`, giảm số worker, xử lý model nhỏ/lớp theo lô.
- `docker compose` không thấy plugin: cài Docker Compose plugin hoặc dùng Portainer stack với file compose.
- Portainer: dùng “Stack” → paste `docker-compose.yml`, env từ `.env`/editor, tạo stack; sau đó `docker compose ps`/logs tương đương.

## 10. Checklist trước khi coi là stable

- [ ] `docker compose config` pass.
- [ ] `docker compose up -d` 4 service healthy.
- [ ] Login admin được; tạo project/upload IFC xử lý xong.
- [ ] Mở 3D, chọn element, xem pset/quantity.
- [ ] Upload tài liệu/tạo thư mục/tải xuống hoạt động.
- [ ] Backup và restore DB/file thử thành công.
- [ ] Đổi mật khẩu/secret; không có `.env` trong release.
- [ ] Theo dõi disk/RAM/CPU sau 24h chạy.