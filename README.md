# License Plate AI — Hệ thống nhận diện biển số xe Việt Nam

Đồ án học kỳ doanh nghiệp của **Nguyễn Nhật Linh**, dùng YOLO để định vị biển số và EasyOCR để đọc ký tự. Ứng dụng giúp nhân viên bãi xe theo dõi lượt vào/ra và đối chiếu ảnh nhận diện. Quản trị viên quản lý danh mục xe và tài khoản Staff. Tài liệu hướng dẫn người mới cài trên Windows 10/11 bằng PowerShell và VS Code.

> **Phiên bản dự án.** Hướng dẫn áp dụng cho nhánh `full-project-testing`, được đối chiếu ngày 2026-11-29. Bước 2 tải nhánh chứa frontend, backend, công cụ AI và kiểm thử. Checkpoint và dữ liệu riêng được cấp tách khỏi Git.

## Mục lục

1. [Tổng quan](#tong-quan)
2. [Chức năng nghiệp vụ](#chuc-nang)
3. [Kiến trúc và thư mục](#kien-truc)
4. [Cài đặt Windows từ đầu](#cai-dat)
5. [Cách ứng dụng hoạt động](#luong-xu-ly)
6. [Cơ sở dữ liệu](#co-so-du-lieu)
7. [API](#api)
8. [Huấn luyện và đánh giá AI](#ai)
9. [Xử lý sự cố](#xu-ly-su-co)
10. [Kiểm thử](#kiem-thu)
11. [Git và GitHub](#git)
12. [Tác giả và hướng phát triển](#tac-gia)

<a id="tong-quan"></a>

## 1. Tổng quan

Hệ thống tìm biển trong ảnh, video hoặc khung từ webcam, lưu ảnh kiểm tra và theo dõi phiên gửi xe. Camera hỗ trợ đọc biển tự động. Nhân viên chọn cổng và xác nhận lượt vào/ra. Phạm vi hiện tại là bản phát triển và demo cục bộ. React và API mặc định chạy trên cùng máy, dùng MySQL cho dữ liệu nghiệp vụ.

| Khu vực | Công nghệ | Vai trò |
|---|---|---|
| Giao diện | React, Vite, JavaScript, CSS, Lucide | Màn hình, bảng dữ liệu, upload và webcam |
| API | Python, FastAPI, Uvicorn, Pydantic | HTTP JSON, multipart, validation và OpenAPI |
| Dữ liệu | MySQL, SQLAlchemy, PyMySQL | Tài khoản, phương tiện, lịch sử và lượt gửi |
| Xác thực | PyJWT/HS256, pwdlib/Argon2 | Ký JWT, băm mật khẩu và kiểm tra quyền |
| AI | Ultralytics YOLO, EasyOCR, PyTorch, OpenCV, Pillow | Kiểm tra ảnh, phát hiện khung, cắt ảnh, đọc ký tự |
| QA | Pytest, FastAPI TestClient, SQLite tạm, Oxlint, Playwright | Kiểm thử API, AI và giao diện |

<a id="chuc-nang"></a>

## 2. Chức năng nghiệp vụ

| Chức năng | Đầu vào → xử lý → đầu ra | API và dữ liệu | Ví dụ và lỗi thường gặp |
|---|---|---|---|
| Đăng nhập JWT | Gửi username/password dạng form, kiểm tra hash, cấp JWT 60 phút. React giữ token trong `sessionStorage`. | `POST /api/auth/login`, `GET /api/auth/me`; `users` | Sai mật khẩu hoặc JWT hết hạn trả 401. |
| Phân quyền Admin/Staff | Backend lấy user theo JWT. Admin quản trị tài khoản và ghi danh mục xe. Staff có quyền đọc xe và vận hành bãi. | `GET/POST /api/auth/users`, các thao tác ghi `/api/vehicles/`; `users`, `vehicles` | Staff gọi xóa hồ sơ xe nhận 403. |
| Dashboard | Tổng hợp xe đăng ký, số nhận diện và hoạt động 7 ngày, số xe trong bãi, lượt vào/ra. | `GET /api/dashboard/stats`, `GET /api/parking/summary`; `vehicles`, `recognition_history`, `parking_sessions` | Tổng lượt vào/ra trên UI tính từ số phiên và số phiên đã ra. |
| Nhận diện ảnh | Upload JPG/JPEG/PNG, phát hiện và đọc biển. Trả chuỗi, bbox, confidence và ảnh đánh dấu. | `POST /api/recognize`; tra `vehicles`, ghi `recognition_history` khi có khung, ảnh ở `data/uploads/` | Ảnh hợp lệ có thể trả `total_plates: 0`. Ảnh sai loại hoặc vượt giới hạn nhận 415/413. |
| Nhận diện video | Upload MP4, lấy mẫu tối đa 8 khung, gộp theo chuỗi biển, trả ảnh và thời điểm. | `POST /api/video/recognize`; tra `vehicles`, xử lý bằng file tạm | Clip trên 60 giây bị từ chối. Khung lỗi một phần có bộ đếm riêng. |
| Camera trực tiếp | Chọn cổng, xin quyền webcam, gửi ảnh tuần tự. Lưu nhận diện sau 3 lần đọc trùng hoặc bấm lưu. Xác nhận thủ công để ghi vào/ra. | `/api/camera/preview`, `/api/camera/log`, `/api/camera/confirm`; `vehicles`, `recognition_history`, `parking_sessions` | Sau khi lưu ảnh, lịch sử ở trạng thái chưa xác nhận vào/ra. Thiếu thiết bị, quyền hoặc timeout có thông báo riêng. |
| Phương tiện | Tìm theo biển, thêm/sửa/xóa hồ sơ, chuẩn hóa chuỗi và kiểm tra loại xe. | `GET/POST /api/vehicles/`, `PUT/DELETE /api/vehicles/{vehicle_id}`; `vehicles` | Dùng `id` dạng số để sửa/xóa. Trùng biển trả 409. |
| Lịch sử | Tìm biển, lọc ngày, phân trang và mở ảnh đã lưu bằng request có JWT. | `GET /api/history`, `GET /api/history/{history_id}/image`; `recognition_history` và file ảnh | Ngày bắt đầu sau ngày kết thúc trả 400. Ảnh thất lạc trả 404. |
| Xe vào/ra | Nhập biển thủ công hoặc xác nhận trên camera. Vào mở phiên; ra đóng phiên. | `/api/parking/check-in`, `/api/parking/check-out`, `/api/parking/summary`, `/api/parking/sessions`; `parking_sessions`, `vehicles` | Vào trùng trả 409; ra khi không có phiên mở trả 404. Xe chưa đăng ký vẫn gửi được. |
| Quản trị và giao diện | CLI tạo Admin đầu tiên, Swagger tạo Staff. Theme lưu trên trình duyệt. | `backend.scripts.create_admin`, `/api/auth/users`; `users` | Staff mới cần tên hợp lệ và mật khẩu 12–128 ký tự. Role kiểm tra qua `/api/auth/me`. |

<a id="kien-truc"></a>

## 3. Kiến trúc và thư mục

```mermaid
flowchart LR
    U["Người dùng"] --> R["React"]
    R -->|"HTTP / JSON / multipart + Bearer JWT"| API["FastAPI"]
    API -->|"Ảnh hoặc khung video"| AI["OpenCV → YOLO → crop → EasyOCR"]
    AI -->|"Biển số, bbox, điểm YOLO"| API
    API -->|"SQLAlchemy và PyMySQL"| DB[("MySQL")]
    API -->|"Ảnh lịch sử"| F["data/uploads"]
    API -->|"JSON hoặc ảnh được bảo vệ"| R
```

React xin quyền thiết bị, xử lý giao diện và gửi request qua `apiFetch`. FastAPI xác thực và điều phối inference hoặc giao dịch. YOLO/EasyOCR tạo kết quả đề xuất. Dữ liệu phương tiện và trạng thái bãi do MySQL quản lý. Khi xác nhận camera, API cập nhật lịch sử và phiên gửi xe theo nghiệp vụ. MySQL giữ đường dẫn ảnh; file được lưu trên đĩa và đọc qua API có JWT.

Cây dưới đây mô tả những đường dẫn đã thấy trong workspace. Các thư mục cục bộ có thể được tạo trong quá trình cài đặt hoặc khi chạy.

```text
vietnam-license-plate-recognition/
├── .env.example                       Mẫu cấu hình
├── .gitignore
├── README.md
├── frontend/
│   ├── package.json, package-lock.json, vite.config.js
│   ├── public/
│   └── src/
│       ├── App.jsx, api.js, navigation.js
│       ├── Login.jsx, Dashboard.jsx, CameraRecognition.jsx
│       ├── ImageRecognition.jsx, VideoRecognition.jsx
│       ├── Vehicles.jsx, History.jsx, Parking.jsx
│       └── components/
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── api/                        Router theo module
│   │   ├── core/                       JWT và mật khẩu
│   │   ├── database/                   Kết nối, session và init_db.py
│   │   ├── models/                     Bảng SQLAlchemy
│   │   └── services/                   AI, lưu ảnh và xử lý bãi xe
│   ├── scripts/create_admin.py
│   └── tests/
├── ai/
│   ├── config/                         Cấu hình fine-tune
│   ├── datasets/                       Dataset và manifest cục bộ
│   ├── models/                         Trọng số cục bộ
│   ├── scripts/                        Kiểm kê, review, train và evaluate
│   ├── tests/
│   └── tools/                          Trang duyệt bounding box
├── data/
│   ├── raw/                            Ảnh đầu vào cục bộ
│   ├── uploads/                        Ảnh lịch sử cục bộ
│   └── results/                        Benchmark, checkpoint và báo cáo
└── docs/
    ├── API_GUIDE.md
    └── AI_TRAINING_GUIDE.md
```

<a id="cai-dat"></a>

## 4. Cài đặt Windows từ đầu

Mở VS Code → **Terminal → New Terminal** và dùng PowerShell. Chạy lệnh backend/AI ở gốc repo và lệnh npm trong `frontend/`. Tạo schema demo riêng cho lần cài thử.

### Bước 1. Cài phần mềm

| Phần mềm | Chọn trên Windows | Nguồn chính thức |
|---|---|---|
| Git | Git for Windows x64 | [Git](https://git-scm.com/install/windows) |
| Python | Python 3.12 x64 có launcher `py`, nên thêm Python vào PATH nếu bộ cài cho phép | [Python cho Windows](https://www.python.org/downloads/windows/) |
| Node.js/npm | Node 22 từ 22.12 hoặc Node 24 LTS cho Vite 8. npm đi kèm Node.js. | [Node.js](https://nodejs.org/en/download) · [Yêu cầu Vite 8](https://vite.dev/blog/announcing-vite8.html) |
| MySQL Server | MySQL Community Server 8.x, cấu hình chạy như dịch vụ Windows và giữ mật khẩu quản trị riêng | [MySQL Server](https://dev.mysql.com/downloads/mysql/) |
| MySQL Workbench | GUI chạy SQL, quản lý kết nối và xem schema | [Workbench](https://dev.mysql.com/downloads/workbench/) |
| VS Code | Bản Windows có lệnh `code` trong PATH | [VS Code cho Windows](https://code.visualstudio.com/docs/setup/windows) |

```powershell
git --version       # Xác nhận Git đã có trong PATH.
py -3.12 --version  # Kiểm tra launcher nhận Python 3.12.
node --version      # Kiểm tra runtime của Vite.
npm.cmd --version   # Kiểm tra npm qua shim Windows.
code --version      # Kiểm tra mở VS Code từ terminal.
mysql --version     # Kiểm tra MySQL client nếu đã thêm bin vào PATH.
```

Mở lại Terminal nếu PATH chưa cập nhật. Dùng `npm.cmd` khi PowerShell chặn `npm.ps1`. Nếu `mysql` chưa có trong PATH, dùng Workbench và chạy `SELECT VERSION();` trên kết nối thành công.

### Bước 2. Clone và đối chiếu phiên bản

```powershell
Set-Location $USERPROFILE
git clone --branch full-project-testing https://github.com/NhatLinh2506/vietnam-license-plate-recognition.git
Set-Location vietnam-license-plate-recognition
code .
```

Lệnh đầu chọn thư mục chứa repo mới. `git clone --branch full-project-testing` tải bản đầy đủ và mở sẵn nhánh này. `Set-Location` vào gốc repo. `code .` mở dự án hiện tại.

```powershell
git branch --show-current
git log -1 --oneline
Test-Path frontend/src/ImageRecognition.jsx
Test-Path backend/app/services/parking_service.py
Test-Path ai/scripts/plate_finetune.py
```

Hai lệnh Git cho biết nhánh và commit đang chạy. Ba lệnh sau đều trả `True` trên nhánh `full-project-testing`. Nếu đã clone từ trước và đang ở nhánh khác, mở Terminal tại bản clone, chạy `git fetch origin` rồi `git switch full-project-testing`. Nếu nhánh chưa có ở máy nhưng xuất hiện trên remote, tạo nhánh theo dõi bằng `git switch --track origin/full-project-testing`.

### Bước 3. Tạo và kích hoạt Python venv

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\Activate.ps1
python --version
python -c "import sys; print(sys.executable)"
```

Lệnh đầu tạo venv mới cho repo. Lệnh thứ hai kích hoạt trong terminal. Hai lệnh cuối phải hiện Python 3.12 và đường dẫn dưới `.venv312\Scripts`. Nếu Windows không tìm thấy `py`, kiểm tra `python --version`; khi đúng 3.12, dùng `python -m venv .venv312` để tạo venv. Nếu policy chặn kích hoạt, dùng trực tiếp `.\.venv312\Scripts\python.exe` thay cho `python` trong các bước dưới. Mỗi terminal mới cần kích hoạt lại hoặc dùng đường dẫn đầy đủ.

### Bước 4. Cài dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.15.0+cpu" "torchvision==0.29.2+cpu"
python -m pip install -r backend/requirements.txt
python -m pip check
python -c "import fastapi, sqlalchemy, pymysql, jwt, ultralytics, easyocr, cv2, torch; print('Imports OK'); print('CUDA:', torch.cuda.is_available())"
```

Nâng pip trong venv trước. Cài cặp wheel CPU trước vì requirements đóng băng cả hậu tố `+cpu`. File requirements cài stack FastAPI/Uvicorn, DB, JWT/Argon2, Pillow/OpenCV, EasyOCR và Ultralytics. `pip check` đối chiếu metadata dependency. Lệnh cuối xác nhận import và khả năng truy cập CUDA. `CUDA: False` là kết quả phù hợp trên cấu hình CPU. [Cài PyTorch chính thức](https://pytorch.org/get-started/locally/)

Nếu không tìm thấy wheel đúng pin, kiểm tra `python -c "import platform; print(platform.architecture())"` và chạy `python -m pip index versions torch --index-url https://download.pytorch.org/whl/cpu`. Nếu index bạn dùng chưa có đúng phiên bản, nhận bộ wheel đã xác minh từ tác giả hoặc thử bộ phiên bản tương thích trong một venv riêng và chạy lại QA. Các lệnh cài phía trên đã chạy thành công trên một venv Python 3.12 mới, bao gồm `pip check` và import các thư viện chính.

### Bước 5. Khởi động MySQL và tạo schema

1. Mở **Services** trong Windows, tìm dịch vụ MySQL và xem trạng thái. Tên khác nhau theo bộ cài.
2. Mở Workbench → tạo kết nối **Standard TCP/IP**. Nhập host `127.0.0.1`, port `3306` và tài khoản quản trị MySQL đã cấu hình. Bấm **Test Connection**.
3. Mở SQL tab trong kết nối quản trị. Sửa placeholder mật khẩu trước khi chạy SQL tạo schema demo và user ứng dụng.

```powershell
Get-Service -Name 'MySQL*'
Test-NetConnection 127.0.0.1 -Port 3306
```

Lệnh đầu liệt kê tên và trạng thái dịch vụ. Lệnh sau cho biết cổng đã nhận kết nối TCP. Nếu dịch vụ dừng, bấm **Start** trong Services hoặc dùng `Start-Service -Name 'TEN_DICH_VU_TU_KET_QUA'` với quyền Windows phù hợp, thay tên đã thấy. Dùng cùng port trong Workbench và `.env`.

```sql
CREATE DATABASE IF NOT EXISTS plate_ai_demo CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'plate_app'@'127.0.0.1' IDENTIFIED BY 'THAY_MAT_KHAU_RIENG_TAI_MAY';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, REFERENCES
    ON plate_ai_demo.* TO 'plate_app'@'127.0.0.1';
SHOW GRANTS FOR 'plate_app'@'127.0.0.1';
```

`CREATE DATABASE` tạo schema demo. `CREATE USER` tạo user chỉ cho kết nối loopback. `GRANT` cấp quyền đọc, ghi và tạo bảng trên schema này. `SHOW GRANTS` dùng để đối chiếu. Với user đã tồn tại, kiểm tra quyền hoặc dùng tên khác rồi cập nhật `DB_USER`. Bước 6 tạo bảng bằng script thực tế của dự án.

### Bước 6. Tạo .env và khởi tạo bảng

```powershell
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
code .env
```

Lệnh đầu chỉ sao chép mẫu khi chưa có `.env`. Lệnh sau mở tệp để điền mật khẩu ứng dụng. [Xem bản mẫu](.env.example).

| Biến | Giá trị mẫu và mục đích |
|---|---|
| `DB_HOST` | `127.0.0.1` cho kết nối TCP cục bộ. Mặc định trong code là `localhost`. |
| `DB_PORT` | `3306`, dạng số. |
| `DB_USER` | `plate_app`, user có quyền trong schema. |
| `DB_PASSWORD` | Mật khẩu MySQL do bạn đặt. Điền theo cú pháp dotenv nếu có ký tự đặc biệt. |
| `DB_NAME` | `plate_ai_demo`, schema đã tạo. |
| `JWT_SECRET_KEY` | Khóa HS256 dài ít nhất 32 ký tự. Đổi khóa sẽ làm token cũ hết hiệu lực. |

Tạo khóa khi dòng `JWT_SECRET_KEY=` còn trống. Lệnh ghi tệp UTF-8 và giữ các dòng khác. Nó dừng nếu dòng khóa đã có giá trị.

```powershell
python -c "from pathlib import Path; import secrets; p=Path('.env'); lines=p.read_text(encoding='utf-8-sig').splitlines(); i=lines.index('JWT_SECRET_KEY='); lines[i]+=secrets.token_hex(32); p.write_text('\n'.join(lines)+'\n', encoding='utf-8')"
git check-ignore -- .env
```

`git check-ignore` phải in `.env`. Giữ mật khẩu và khóa tại máy, chia sẻ `.env.example`. Đường dẫn YOLO `ai/models/license_plate.pt` được đặt trong code, vì vậy thêm `MODEL_PATH` vào dotenv không đổi model đang dùng.

```powershell
python -m backend.app.database.init_db
python -c "from sqlalchemy import text; from backend.app.database.connection import engine; c=engine.connect(); print(c.execute(text('SELECT 1')).scalar_one()); c.close()"
```

Script đầu kết nối MySQL và gọi `create_all` để tạo bảng đang thiếu. Lệnh sau thử đọc `SELECT 1`. Nếu schema đang dùng cần sửa cấu trúc, lập migration riêng và kiểm thử trên bản sao dữ liệu. `create_all` chỉ xử lý bảng chưa tồn tại.

```sql
USE plate_ai_demo;
SHOW TABLES;
SELECT COUNT(*) AS so_tai_khoan FROM users;
SELECT COUNT(*) AS so_phuong_tien FROM vehicles;
```

Các lệnh trên giúp xem bốn bảng và dữ liệu mẫu trong Workbench. Init tạo cấu trúc; Admin được tạo tại bước 10.

### Bước 7. Chuẩn bị YOLO và EasyOCR

`license_plate.pt` là checkpoint Ultralytics YOLO Detection. YOLO tìm vùng biển, EasyOCR dùng trọng số riêng để đọc ký tự. Git bỏ qua `*.pt` và `*.pth`. Chưa xác minh được URL tải công khai của checkpoint dự án. Nhận bản được phép sử dụng và SHA-256 từ tác giả, rồi đặt vào thư mục model.

```powershell
New-Item -ItemType Directory -Path ai/models -Force
$plateCheckpoint = Read-Host 'Đường dẫn checkpoint đã nhận từ tác giả'
if (Test-Path -LiteralPath 'ai/models/license_plate.pt') { throw 'Đã có model, hãy đối chiếu hash.' }
Copy-Item -LiteralPath $plateCheckpoint -Destination 'ai/models/license_plate.pt'
Get-FileHash -Algorithm SHA256 -LiteralPath 'ai/models/license_plate.pt'
python -B -c "from pathlib import Path; from ai.scripts.plate_runtime import setup_local_runtime, load_local_detector; setup_local_runtime(); m=load_local_detector(Path('ai/models/license_plate.pt')); print(m.task, m.names)"
```

Tạo thư mục đích, đọc đường dẫn nguồn, chặn ghi đè, sao chép và đối chiếu SHA-256 với tác giả. Lệnh Python thử tải model và kiểm tra class mapping `{0: 'license_plate'}`. Chỉ nạp checkpoint đã xác minh nguồn. Nếu thiếu module `plate_runtime`, kiểm tra phiên source ở bước 2.

```powershell
python -B -c "import easyocr; easyocr.Reader(['en'], gpu=False, download_enabled=True); print('EasyOCR cache ready')"
python -B -c "from backend.app.services.plate_ocr import load_easyocr; load_easyocr(); print('Offline EasyOCR ready')"
```

Lệnh đầu lấy trọng số EasyOCR khi cache chưa có. Lệnh sau xác minh loader của API đọc được trong chế độ offline. Cache thường ở `$USERPROFILE\.EasyOCR\model`. Nếu đặt `EASYOCR_MODULE_PATH`, dùng cùng giá trị khi chuẩn bị cache và chạy backend. API inference hiện dùng CPU. CUDA cần thử ở môi trường AI riêng. [EasyOCR Reader](https://jaided.ai/easyocr/documentation/)

### Bước 8. Chạy FastAPI

```powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Chạy ở gốc repo với venv đã kích hoạt. `uvicorn` chạy ASGI, `backend.app.main:app` trỏ tới đối tượng FastAPI, `--host` giữ server ở loopback, `--port 8000` khớp cấu hình React và `--reload` nạp lại code khi phát triển. Giữ terminal mở.

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/health'
Start-Process 'http://127.0.0.1:8000/docs'
```

Lệnh đầu mong đợi `status: ok` từ tiến trình FastAPI. Lệnh sau mở Swagger. Kết nối DB được kiểm tra riêng ở bước 6, tải AI kiểm tra ở bước 7.

### Bước 9. Chạy Frontend

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host localhost --port 5173 --strictPort
```

Mở terminal khác ở gốc repo rồi chuyển vào `frontend`. `npm.cmd ci` cài đúng lockfile; khi chủ động thay đổi dependency mới dùng `npm.cmd install` để cập nhật lockfile. Lệnh cuối chạy Vite và cố định cổng ở 5173. Mở [giao diện](http://localhost:5173). React gọi `http://127.0.0.1:8000`; CORS cho phép `localhost:5173` và `127.0.0.1:5173`.

### Bước 10. Tạo tài khoản Admin

Tại gốc repo trong terminal đã kích hoạt venv:

```powershell
python -m backend.scripts.create_admin
```

CLI hỏi username tối thiểu 3 ký tự và yêu cầu nhập mật khẩu hai lần bằng `getpass`. Chọn mật khẩu riêng tối thiểu 12 ký tự. Script tạo hash và role `admin` khi username còn trống. Đăng nhập tài khoản đó trong React. Có thể bấm **Authorize** trong Swagger, gọi `GET /api/auth/me` để xem role, rồi tạo Staff qua `POST /api/auth/users` theo [hướng dẫn API](docs/API_GUIDE.md).

### Bước 11. Checklist sau cài đặt

- [ ] MySQL trả `SELECT 1` và Workbench thấy đủ bốn bảng.
- [ ] `/api/health` trả `status: ok`, Swagger mở được.
- [ ] React mở ở 5173. Đăng nhập sai hiển thị lỗi, đăng nhập đúng vào dashboard.
- [ ] `/api/auth/me` cho đúng role; Staff gọi API quản trị nhận 403.
- [ ] Tải được YOLO và EasyOCR offline.
- [ ] Thử JPG/PNG có biển được phép dùng, xem bbox, confidence và ảnh trong lịch sử.
- [ ] Thử MP4 ngắn, đối chiếu biển và thời điểm mẫu.
- [ ] Bật webcam, lưu nhận diện, đối chiếu ảnh rồi xác nhận lượt vào/ra trên schema demo.
- [ ] Kiểm tra trạng thái và giờ trong **Quản lý bãi xe**, hướng và ảnh trong **Lịch sử nhận diện**.

<a id="luong-xu-ly"></a>

## 5. Cách ứng dụng hoạt động

### A. Nhận diện ảnh

```mermaid
sequenceDiagram
    actor U as Nhân viên
    participant R as React
    participant F as FastAPI
    participant P as OpenCV, YOLO, EasyOCR
    participant S as File uploads
    participant D as MySQL
    U->>R: Chọn ảnh và bấm nhận diện
    R->>F: POST /api/recognize, multipart file và Bearer JWT
    F->>F: Xác thực, kiểm tra byte, loại ảnh và kích thước
    F->>P: Giải mã và nhận diện ảnh
    P-->>F: Khung, chuỗi OCR chuẩn hóa và ảnh đánh dấu
    alt Có khung phát hiện
        F->>S: Lưu ảnh gốc
        F->>D: Tra xe và ghi recognition_history hướng UNKNOWN
    else Không có khung
        F->>F: Trả danh sách rỗng
    end
    F-->>R: JSON kết quả
    R-->>U: Hiện biển, bbox, điểm YOLO và ảnh
```

1. React kiểm tra loại và kích thước, tạo URL preview tại trình duyệt. Request dùng trường multipart `file`.
2. Backend nhận JPEG hoặc PNG, tối đa **10 MiB** và **16 triệu pixel**. Pillow đọc header và đối chiếu nội dung với MIME trước khi OpenCV giải mã.
3. API production dùng YOLO trên CPU với `imgsz=640` và `conf=0.25`. Tọa độ bbox `[x1, y1, x2, y2]` ứng với pixel ảnh đầu vào. Service giới hạn giá trị theo biên ảnh trước khi cắt.
4. Crop baseline được phóng 2× bằng bicubic. EasyOCR dùng ngôn ngữ `en` và danh sách cho phép gồm số, chữ hoa, dấu chấm và gạch ngang. Service sắp mảnh theo tọa độ rồi ghép; chuỗi cuối viết hoa và chỉ giữ A–Z, 0–9. Điểm `confidence` trong API là của YOLO. Dòng chữ nghiêng hoặc hai hàng có thể khiến thứ tự mảnh bị đọc sai.
5. API trả `success`, `total_plates`, `plates` và `result_image` dạng data URL. Mỗi khung được liên kết với vehicle nếu tìm thấy biển. Nếu YOLO thấy khung mà OCR trống, lịch sử dùng `UNKNOWN` cho biển. Một ảnh có nhiều khung có thể sinh nhiều bản ghi cùng trỏ tới một file ảnh.
6. Lưu lịch sử dùng MySQL. Nếu ghi DB lỗi, backend rollback và cố dọn file mới tạo. Ảnh upload chỉ tạo nhận diện, trạng thái bãi do luồng xác nhận xe quản lý.

### B. Nhận diện video

React gửi một MP4 qua `POST /api/video/recognize`. API nhận file tối đa **100 MiB**, tối đa **60 giây**, kiểm tra FPS và frame count, mở bằng OpenCV và chọn tối đa 8 vị trí phân bố trong clip. Video hợp lệ cần codec mà OpenCV giải mã được. Mẫu được mã hóa JPEG, đi qua cùng service YOLO/OCR. Kết quả gộp theo **chuỗi biển đã chuẩn hóa** và giữ detection có confidence YOLO cao hơn. Tra cứu trạng thái đăng ký được gom một lần cho các biển thu được.

API trả thời lượng, số mẫu xử lý được, số mẫu lỗi, số biển và danh sách `events` gồm biển, confidence, thời điểm, trạng thái đăng ký và ảnh kết quả. Khi không đọc được mẫu nào, API báo 400. File MP4 tạm được dọn trong `finally`. Kết quả video được trả vào UI và không tự tạo lịch sử hay lượt bãi. Xe xuất hiện giữa hai khung lấy mẫu có thể bị bỏ sót. Hai chuỗi OCR khác nhau cho cùng biển có thể hiện thành hai mục.

### C. Camera trực tiếp

1. Nhân viên chọn **Cổng vào** hoặc **Cổng ra** và **Bật camera**. Trình duyệt xin quyền, có thể chọn thiết bị trong danh sách. Nếu cấu hình thiết bị báo không tìm thấy hoặc không hỗ trợ, ứng dụng thử cấu hình mặc định.
2. React hiển thị stream và lấy ảnh JPEG. Chiều rộng khung gửi lên không vượt 1280 px. Các lần preview chạy tuần tự, chờ khoảng **1,8 giây** sau lượt quét. Request preview timeout sau 15 giây.
3. `/api/camera/preview` giới hạn ảnh 5 MiB và 16 triệu pixel, đọc AI, lọc biển đã chuẩn hóa 5–12 ký tự và trả ảnh cắt biển. API trả mã xác nhận ứng với ảnh và tài khoản, hết hạn sau khoảng 5 phút. Chỉ preview không ghi lịch sử.
4. UI chọn ứng viên theo confidence YOLO. Ba lượt đọc trùng liên tiếp tự gọi `/api/camera/log`. Nhân viên có thể lưu sớm bằng nút **Lưu nhận diện** để tạo bản ghi `UNKNOWN`. Giao diện giữ lượt nhận diện gần đây theo biển, dọn mục ít thấy sau khoảng 30 giây hoặc ảnh đã cũ quá 4 phút để giảm lặp.
5. Khi đối chiếu ảnh và bấm **Xác nhận xe vào/ra**, React gọi `/api/camera/confirm` với ảnh và mã đã khớp cùng hướng `IN` hoặc `OUT` theo cổng chọn. Server cập nhật cùng bản ghi lịch sử hoặc tạo bản ghi nếu cần, đồng thời thay đổi phiên gửi xe. Lịch sử đã lưu từ trước vẫn tồn tại nếu giao dịch bãi không thành công.
6. Bấm **Tắt camera** hoặc chuyển trang để hủy preview đang chờ, dừng track và giải phóng thiết bị. Cổng do người vận hành chọn. Ba lần đọc trùng là điều kiện tự lưu ảnh, chưa chứng minh chuỗi OCR đúng hoặc hướng xe di chuyển.

### D. Đăng nhập, Bearer token và quyền

```mermaid
sequenceDiagram
    participant R as React
    participant L as API login
    participant D as MySQL
    participant A as API bảo vệ
    R->>L: Form username và password
    L->>D: Tìm user và lấy hash
    D-->>L: Tài khoản, role và hash
    L->>L: pwdlib kiểm tra mật khẩu, ký JWT
    L-->>R: access_token, username, role, expires_in
    R->>A: Request với Authorization Bearer
    A->>A: Kiểm tra chữ ký, hạn và sub
    A->>D: Đọc người dùng theo ID
    D-->>A: Role hiện tại
    A-->>R: Dữ liệu hoặc 401/403
```

JWT HS256 có `sub` là ID người dùng, `iat` và `exp`. API đọc role từ database. React lưu token theo phiên tab và dọn khi đăng xuất hoặc khi request trả 401 cho token hiện tại. Backend hiện cấp token 60 phút. Đăng xuất trên React dọn phiên trình duyệt; token đã cấp vẫn có hạn theo chữ ký và `exp`.

### E. Danh mục phương tiện

`GET /api/vehicles/` tìm theo một phần biển đã chuẩn hóa. Admin dùng POST để đăng ký, PUT theo `id` để cập nhật và DELETE theo `id` để xóa hồ sơ. Input biển phải đạt 5–12 ký tự sau chuẩn hóa; `vehicle_type` nhận `car`, `motorbike` hoặc `other`. Owner có thể rỗng. Ràng buộc UNIQUE chặn trùng biển. Nếu xóa hồ sơ xe, lịch sử và phiên gửi còn giữ chuỗi biển; khóa ngoại thay thành NULL.

### F. Xe vào/ra

Check-in tạo bản ghi `parking_sessions` với `active_plate` bằng biển đã chuẩn hóa; UNIQUE chặn hai phiên cùng biển đang mở. Xe đã đăng ký có `vehicle_id` và cờ `was_registered`. Xe khách có thể có `vehicle_id = NULL`. Check-out tìm bản ghi theo `active_plate`, khóa dòng khi cập nhật, đặt `active_plate = NULL` và ghi `check_out_at`. Dashboard đếm xe trong bãi bằng số bản ghi còn active. Lệnh nhập thủ công quản lý phiên bãi; luồng camera mới liên kết ảnh và lịch sử nhận diện với thao tác vào/ra.

<a id="co-so-du-lieu"></a>

## 6. Cơ sở dữ liệu

```mermaid
erDiagram
    VEHICLES o|--o{ RECOGNITION_HISTORY : "liên kết qua vehicle_id"
    VEHICLES o|--o{ PARKING_SESSIONS : "liên kết qua vehicle_id"
    USERS {
        int id PK
        string username UK
        string password_hash
        string role
    }
    VEHICLES {
        int id PK
        string plate_number UK
        string vehicle_type
        string owner_name
    }
    RECOGNITION_HISTORY {
        int id PK
        int vehicle_id FK
        string plate_number
        float confidence
        string image_path
        string direction
        datetime recognized_at
    }
    PARKING_SESSIONS {
        int id PK
        int vehicle_id FK
        string plate_number
        string active_plate UK
        boolean was_registered
        datetime check_in_at
        datetime check_out_at
    }
```

| Bảng | Trường và kiểu theo model | Khóa và quy tắc |
|---|---|---|
| `users` | `id INT`; `username VARCHAR(50)`; `password_hash VARCHAR(255)`; `role VARCHAR(20)` | PK tự tăng; username UNIQUE; role mặc định ORM là `staff`. |
| `vehicles` | `id INT`; `plate_number VARCHAR(20)`; `vehicle_type VARCHAR(30)`; `owner_name VARCHAR(100)` | PK tự tăng; plate UNIQUE/index; owner có thể NULL. |
| `recognition_history` | `id INT`; `vehicle_id INT`; `plate_number VARCHAR(20)`; `confidence FLOAT`; `image_path VARCHAR(255)`; `direction VARCHAR(10)`; `recognized_at DATETIME` | PK tự tăng; vehicle_id có thể NULL, FK tới vehicles với `ON DELETE SET NULL`; ảnh có thể NULL; hướng mặc định ORM `UNKNOWN`; thời điểm do DB tạo. |
| `parking_sessions` | `id INT`; `vehicle_id INT`; `plate_number VARCHAR(20)`; `active_plate VARCHAR(20)`; `was_registered BOOLEAN`; `check_in_at DATETIME`; `check_out_at DATETIME` | PK tự tăng; plate có index; active_plate UNIQUE và NULL khi ra; FK vehicle_id SET NULL; check-in mặc định thời điểm DB; check-out nullable. |

JWT mang ID user và được xác minh bằng bảng `users`; models hiện tại không khai báo FK từ bảng nghiệp vụ tới user. Dữ liệu đi từ React qua request → FastAPI → Pydantic/SQLAlchemy → MySQL. Giữ cả database lẫn `data/uploads/` khi sao lưu môi trường có lịch sử, vì bản ghi DB giữ đường dẫn ảnh.

<a id="api"></a>

## 7. API

Swagger ở [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). `/openapi.json` là schema của **phiên backend đang chạy**. Bảng dưới liệt kê 22 operations đối chiếu từ workspace. Yêu cầu Admin đồng thời cần JWT. [Request, JSON mẫu, lỗi và hướng dẫn Swagger/PowerShell](docs/API_GUIDE.md) cung cấp chi tiết từng operation.

| HTTP và endpoint | Quyền | Đầu vào chính | Thành công |
|---|---|---|---|
| `GET /` | Công khai | — | 200 thông điệp API |
| `GET /api/health` | Công khai | — | 200 trạng thái |
| `POST /api/auth/login` | Công khai | Form username/password | 200 token |
| `GET /api/auth/me` | JWT | — | 200 id/username/role |
| `GET /api/auth/users` | Admin | — | 200 danh sách user |
| `POST /api/auth/users` | Admin | JSON username/password | 201 Staff |
| `GET /api/dashboard/stats` | JWT | — | 200 thống kê và chuỗi ngày |
| `POST /api/recognize` | JWT | Multipart file | 200 kết quả ảnh |
| `POST /api/video/recognize` | JWT | Multipart file | 200 kết quả video |
| `POST /api/camera/preview` | JWT | Multipart file | 200 biển, ảnh cắt và mã xác nhận |
| `POST /api/camera/log` | JWT | Multipart file/confirmation_token | 201 history_id |
| `POST /api/camera/confirm` | JWT | Multipart file/confirmation_token/direction | 201 session/history_id |
| `GET /api/vehicles/` | JWT | Query search/limit | 200 danh sách xe |
| `POST /api/vehicles/` | Admin | JSON plate_number/vehicle_type/owner_name | 201 xe |
| `PUT /api/vehicles/{vehicle_id}` | Admin | ID và JSON như POST | 200 xe mới |
| `DELETE /api/vehicles/{vehicle_id}` | Admin | ID | 204, body rỗng |
| `GET /api/history` | JWT | Query search/start_date/end_date/limit | 200 danh sách |
| `GET /api/history/{history_id}/image` | JWT | ID | 200 binary ảnh |
| `POST /api/parking/check-in` | JWT | JSON plate_number | 201 lượt vào |
| `POST /api/parking/check-out` | JWT | JSON plate_number | 200 lượt ra |
| `GET /api/parking/summary` | JWT | — | 200 số xe/lượt |
| `GET /api/parking/sessions` | JWT | Query limit | 200 danh sách lượt |

<a id="ai"></a>

## 8. Huấn luyện và đánh giá AI

Chuẩn bị ảnh được phép sử dụng, gán bounding box, duyệt nhóm và tạo split trước khi chạy train. Dùng class `0: license_plate`. Tác vụ `plate_review build` xuất ảnh/nhãn, `data.yaml` và `manifest.json`. Tách ảnh gần trùng và cùng xe/phiên quay theo nhóm. Tập test dùng ảnh thật đã xác minh và không tham gia chọn cấu hình trong lúc train.

```powershell
python -B -m ai.scripts.plate_finetune --device-info
python -B -m ai.scripts.plate_finetune --dataset ai/datasets/vietnam_plates/prepared/v1 --device cpu --name demo-check
```

Lệnh đầu in khả năng thực tế của PyTorch/CUDA. Lệnh sau kiểm tra dataset và cấu hình mà chưa train; cần tạo snapshot theo [hướng dẫn AI](docs/AI_TRAINING_GUIDE.md) trước. Hướng dẫn có lệnh duyệt, tạo snapshot, train với `--train`, kiểm tra `weights/best.pt`, so sánh checkpoint, inference và nguyên tắc tích hợp.

| Khái niệm | Cách đọc |
|---|---|
| Epoch, batch, imgsz | Số vòng huấn luyện, số ảnh mỗi batch và cỡ ảnh đầu vào. Batch/imgsz ảnh hưởng RAM, VRAM và tốc độ. |
| Confidence và IoU | Confidence dùng lọc dự đoán; IoU đo vùng giao chia vùng hợp giữa khung dự đoán và khung chuẩn. |
| Precision, Recall, mAP | Precision đo phần dự đoán đúng; Recall đo phần nhãn thật tìm được. mAP tính theo đường precision–recall và ngưỡng IoU; mAP50–95 trung bình qua nhiều mức IoU. |
| Exact plate accuracy và CER | Exact yêu cầu đúng toàn bộ chuỗi chuẩn hóa. CER lấy số thao tác sửa ký tự chia tổng số ký tự chuẩn. |

Lượt audit đã đo lại trên 22 ảnh ô tô ở 640, mAP50 của model production là 99,50% và của fine-tune là 88,32%. Với pipeline EasyOCR trên khung YOLO production ở 640, tập chẩn đoán đọc đúng toàn biển 0/16 ảnh một dòng và 1/11 ảnh hai dòng. Đây là các tập nhỏ. Chưa đủ bằng chứng về độ chính xác trên webcam thực tế theo từng điều kiện. Kết quả detector và đọc đúng toàn biển là hai phép đo riêng. Checkpoint production vẫn là `ai/models/license_plate.pt`.

<a id="xu-ly-su-co"></a>

## 9. Xử lý sự cố

| Dấu hiệu | Kiểm tra nguyên nhân | Cách xử lý và xác minh |
|---|---|---|
| MySQL không kết nối | Dịch vụ, host/port, `Test-NetConnection 127.0.0.1 -Port 3306` | Khởi động đúng service. Mở Workbench và chạy lại `SELECT 1` từ venv. |
| `Access denied` / sai mật khẩu MySQL | User/host MySQL có khớp `DB_USER`/`DB_HOST`? `SHOW GRANTS` trên kết nối quản trị. | Sửa cấu hình cục bộ cho đúng account và schema. Nếu cần sửa quyền, thực hiện trên schema demo trước rồi thử kết nối lại. |
| PyMySQL báo cần `cryptography` khi xác thực | Đọc thông báo về `caching_sha2_password` hoặc `sha256_password`. | Trong venv, chạy `python -m pip install "PyMySQL[rsa]==1.2.4"`, rồi thử lại `SELECT 1`. [PyMySQL](https://pymysql.readthedocs.io/en/latest/user/installation.html) |
| `ModuleNotFoundError: backend` hoặc `ai` | `Get-Location` và `Test-Path backend/app/main.py`. Kiểm tra phiên source. | Chạy `python -m backend.app.database.init_db` hoặc script dạng `-m` từ gốc repo. |
| Thiếu thư viện / no matching distribution | Kiểm tra `sys.executable`, Python 3.12 x64, pin và index PyTorch. | Cài theo bước 4 rồi chạy `python -m pip check` và thử import. |
| Model YOLO thiếu | `Test-Path ai/models/license_plate.pt` và SHA-256 | Đặt checkpoint do tác giả cung cấp tại đường dẫn đúng. Thử load lại theo bước 7. |
| EasyOCR không có trọng số | Cache của user đang chạy và `EASYOCR_MODULE_PATH` | Chạy bước chuẩn bị cache. Xác minh loader offline tải được. |
| `CUDA: False` | `python -B -m ai.scripts.plate_finetune --device-info`; nếu có NVIDIA, chạy `nvidia-smi`. | Chạy inference CPU. Thử wheel/driver tương thích trong môi trường GPU riêng rồi kiểm tra lại CUDA. |
| HTTP 401 | Swagger Authorize, có Bearer chưa, token hết hạn chưa? | Đăng nhập lại hoặc Authorize bằng tài khoản thử. `GET /api/auth/me` phải trả 200. |
| HTTP 403 | Role đang là Staff hoặc ảnh ngoài path được phép | Kiểm tra `/api/auth/me`. Admin thực hiện CRUD xe. Với ảnh, xem lại đường dẫn lưu; giữ whitelist của uploads. |
| HTTP 422 | Xem `detail` và `loc` trong Swagger | Sửa field và kiểu. PUT xe dùng `id` số, gửi biển và loại theo enum. Chạy lại tới 200/201/204 tùy API. |
| Lỗi CORS | URL frontend, console/network request và port | Chạy Vite theo bước 9. Truy cập `localhost:5173`, kiểm tra backend cổng 8000 và origin đã cho phép. |
| React build failed | `node --version`, chạy trong `frontend`, xem stack đầu tiên | Dùng Node tương thích, `npm.cmd ci` rồi `npm.cmd run build`. |
| Camera không tìm thấy hoặc bị chặn | Quyền trang, Windows Camera, danh sách thiết bị, web origin | Chọn đúng camera, tải lại nếu trình duyệt yêu cầu sau khi đổi quyền. Kiểm tra bằng ứng dụng Camera của Windows; quay lại bật và xem số khung quét tăng. |
| Camera có hình nhưng không đọc biển | Khoảng cách, góc, ánh sáng, ảnh cắt và response của preview | Đặt biển rõ và ổn định trong khung. Khi chuỗi đã đúng có thể dùng **Lưu nhận diện** hoặc chờ 3 lượt đọc trùng, rồi mở lịch sử để kiểm tra. |
| YOLO phát hiện 0 biển | `total_plates` và ảnh nguồn, thử ảnh có nhãn rõ | Đưa ảnh rõ hơn, dùng benchmark debug có nguồn hợp lệ; so bbox với nhãn chuẩn. |
| OCR đọc sai | Kiểm tra crop và chuỗi theo ảnh, trường hợp hai hàng hoặc ký tự giống nhau | Chụp ảnh rõ hơn, so ký tự và thử cấu hình ngoại tuyến. Dùng Exact/CER có nhãn để xác minh thay đổi trước khi triển khai. |
| Video upload lỗi | MP4, codec, thời lượng, MIME, giới hạn 100 MiB và status 400/413/415 | Thử clip ngắn mà OpenCV mở được. Đối chiếu `sampled_frames` và `failed_frames` trong kết quả. |
| Push GitHub thất bại | `git status --branch`, URL origin, nhánh đích, lỗi xác thực/quyền | Dùng credential của tài khoản được cấp quyền. Nếu nhánh đã tiến, fetch và xử lý khác biệt. Đối chiếu ref bằng `git ls-remote --heads origin ten-nhanh` sau khi push. |

<a id="kiem-thu"></a>

## 10. Kiểm thử

Các lệnh dưới dành cho source đã đồng bộ ở bước 2. Chạy backend và AI ở gốc. Kiểm thử tích hợp ghi vào **SQLite tạm**. Chỉ chạy bước demo ghi dữ liệu trên schema demo.

```powershell
python -m compileall -q backend ai/scripts
python -c "from backend.app.main import app; print(app.title); print(len(app.openapi()['paths']))"
python -m pip install pytest
python -m pytest -p no:cacheprovider -q backend/tests ai/tests
```

Compile kiểm tra cú pháp. Import kiểm tra FastAPI và tạo được OpenAPI, cần các biến cấu hình hợp lệ như bước 6. Các lệnh cuối cài runner test riêng và chạy bộ test; pytest không phải runtime dependency của API.

```powershell
Push-Location frontend
npm.cmd run lint
npm.cmd run build
Pop-Location
```

`Push-Location`/`Pop-Location` chuyển thư mục tạm. `npm run lint` dùng **Oxlint** theo `package.json`; repo hiện dùng công cụ này cho tác vụ lint. Vite build xuất `frontend/dist/`. Kiểm tra HTTP health ở bước 8, benchmark YOLO/EasyOCR ở [hướng dẫn AI](docs/AI_TRAINING_GUIDE.md).

Lượt kiểm tra tài liệu 2026-11-29 đã cài thư viện backend trong venv Python 3.12 mới, chạy `npm ci` trong thư mục sạch, chạy lint và build frontend, chạy 38 bài pytest với 26 subtest, nạp YOLO và EasyOCR ngoại tuyến, và thử `SELECT 1` chỉ đọc trên MySQL. Lượt audit 2026-11-28 đã chạy 10 nhóm Playwright trên Edge với fixture và lấy khung camera cho AI trong bộ nhớ. Các phần chưa được xác minh gồm độ chính xác webcam trên ảnh có nhãn, ghi đồng thời trên MySQL thử và cài lại toàn bộ stack trên một máy Windows khác. Xem chi tiết trong [báo cáo audit](docs/PROJECT_AUDIT_REPORT.md) và [bảng kiểm thử](docs/TEST_CASES.md).

<a id="git"></a>

## 11. Git và GitHub

Clone theo bước 2. Dùng nhánh riêng cho thay đổi. Ví dụ sau chỉ stage các tệp tài liệu và mẫu cấu hình.

```powershell
git status --short --branch
git switch -c docs/huong-dan-windows
git add -- README.md .env.example docs/API_GUIDE.md docs/AI_TRAINING_GUIDE.md
git diff --cached --name-status
git diff --cached --check
git commit -m "docs: add Vietnamese Windows and API guides"
git push -u origin docs/huong-dan-windows
```

Xem working tree trước, tạo nhánh, chọn từng tệp, xem danh sách và kiểm tra whitespace của phần đã stage. `commit` chụp snapshot đã stage, còn `push -u` gửi nhánh và thiết lập upstream. Tạo pull request để review. Đối chiếu nội dung stage trước khi commit; dùng `git diff --cached` nếu cần xem nội dung.

Đồng bộ khi working tree sạch:

```powershell
git switch main
git pull --ff-only origin main
```

Lệnh đầu chọn main. Lệnh sau chỉ cập nhật fast-forward. Nếu báo phân kỳ, dùng `git status`, `git fetch origin` và xem `git log --oneline --left-right HEAD...origin/main` trước khi chọn cách đồng bộ. Nếu đang xử lý merge conflict, đọc marker trong từng file, giữ nội dung đúng, chạy test, `git add -- đường-dẫn-tệp` đã xử lý rồi tiếp tục merge theo `git status`. Với merge đang dở chưa muốn tiếp tục, dùng `git merge --abort` sau khi xác nhận mình đang ở trạng thái merge.

`.gitignore` giữ `.env`, venv, `node_modules`, `dist`, ảnh người dùng, dataset cục bộ, cache OCR, checkpoint và kết quả chạy khỏi Git. `.env.example` chỉ chứa giá trị mẫu. Tách việc phân phối checkpoint và sao lưu dữ liệu khỏi quy trình push source. Dùng `git check-ignore -- .env ai/models/license_plate.pt` để kiểm tra quy tắc. Tệp đã tracked cần kiểm tra riêng bằng `git ls-files`.

<a id="tac-gia"></a>

## 12. Tác giả và hướng phát triển

**Nguyễn Nhật Linh**. [GitHub cá nhân](https://github.com/NhatLinh2506) · [Repository](https://github.com/NhatLinh2506/vietnam-license-plate-recognition).

Các hướng tiếp theo gồm cải thiện YOLO cho biển nhỏ và góc khó; đánh giá EasyOCR trên ảnh một dòng, hai dòng có văn bản chuẩn; bổ sung dataset camera thật được cấp quyền; đo hiệu năng và chất lượng theo vị trí cổng; kiểm tra tải và xung đột giao dịch trên MySQL thử nghiệm; chuẩn bị cấu hình truy cập và quyền camera cho triển khai ngoài máy cục bộ.
