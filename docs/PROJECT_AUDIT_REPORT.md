# Báo cáo audit dự án nhận diện biển số xe

Ngày kiểm thử 2026-11-28 theo giờ Việt Nam. Dự án chạy qua các luồng đăng nhập, phân quyền, dashboard, nhận diện ảnh/video/camera, phương tiện, lịch sử và bãi xe trong môi trường kiểm thử. Các sửa lỗi chính xử lý phản hồi xác thực chứa mật khẩu nhập sai, dependencies thiếu và phản hồi video khi đọc khung hình thất bại. Điểm yếu cần lưu ý khi demo là độ chính xác OCR, đặc biệt với biển ô tô một dòng trong tập đã đo.

## Phạm vi và checkpoint

- Làm việc trên HEAD `d566973` và các thay đổi đang có trong working tree. Checkpoint tại `data/results/project-audit/checkpoint-20261128-211957/` gồm HEAD, trạng thái Git, patch working tree, patch index và 34 tệp nguồn chưa được theo dõi. Hash của từng tệp sao chép đã được đối chiếu. Thư mục checkpoint nằm trong Git ignore.
- API tích hợp ghi vào SQLite tạm, bật kiểm tra khóa ngoại. Browser chạy Vite và Edge cục bộ, sử dụng camera và API fixture. Khung hình vật lý và mẫu AI được xử lý tại máy. MySQL đang vận hành chỉ được kiểm tra trong giao dịch READ ONLY.
- Cấu trúc React và các luồng đang hoạt động được sử dụng nguyên bản để chạy kiểm thử regression. Việc ghi xe vào/ra từ camera vẫn qua xác nhận của nhân viên.

## Cấu trúc và phạm vi sử dụng

| Khu vực | Điểm vào và phụ thuộc | Kết luận audit |
|---|---|---|
| Frontend | `frontend/src/main.jsx` → `App.jsx` → layout và các module theo hash | Tất cả màn hình nghiệp vụ được tham chiếu bởi Workspace. API dùng chung `apiFetch`. Vite dùng Oxlint. |
| Backend | `backend/app/main.py`, router `auth`, `dashboard`, `camera`, `parking`, `vehicles`, `video` | Các route nghiệp vụ hiện diện trong OpenAPI. Preview, lưu nhận diện và xác nhận bãi xe có các trách nhiệm riêng trong cùng luồng. |
| AI | `backend/app/services/plate_service.py` và `ai/scripts/` | Production dùng YOLO và EasyOCR. Các script CLI đánh giá, chuẩn bị nhãn, review và fine-tune có điểm vào sử dụng riêng. PaddleOCR vẫn có adapter tùy chọn cho benchmark. |
| Database | `backend/app/database/connection.py`, `models/tables.py`, script `init_db.py` | MySQL và SQLAlchemy dùng session theo request. Hai script khởi tạo database/tạo Admin là CLI vận hành. `init_db.py` import models để đăng ký metadata. |

`/api/auth/users` dùng cho quản trị tài khoản qua API dù các màn hình hiện tại chưa gọi. `backend/scripts/create_admin.py`, `ai/scripts/recognize_plate.py`, các script dataset/benchmark và trang review HTML được giữ vì có điểm vào ngoài React.

## Lỗi đã phát hiện và xử lý

| Mức | Vấn đề và bằng chứng | Sửa và xác minh |
|---|---|---|
| P0 | API tạo Staff phản chiếu mật khẩu không hợp lệ trong lỗi 422. Tái hiện bằng mật khẩu fixture. | Lọc dữ liệu nhập và ngữ cảnh lỗi ở request xác thực. Regression vẫn nhận 422 và trường lỗi, mật khẩu không xuất hiện. |
| P0 | `requirements.txt` thiếu PyJWT, PyMySQL, pwdlib với Argon2 và SQLAlchemy. Bốn thư viện hiện có trong venv nên lỗi bị che khi chạy trên máy phát triển. | Bổ sung pin dùng thực tế và chuyển danh sách sang UTF-8. Pip dry-run xác minh bốn package; pip check venv báo dependencies hợp lệ. |
| P1 | Hash lưu sai có thể phát sinh ngoại lệ ở đăng nhập. Lỗi kết nối khi truy vấn qua dependency chưa có JSON 503 riêng. | Từ chối hash lỗi với 401 chung, dùng hash kiểm tra cho tên không tồn tại và xử lý lỗi kết nối bằng 503 chung. Fixture xác nhận phản hồi tránh chi tiết nội bộ. |
| P1 | Giới hạn byte chưa giới hạn được số pixel ảnh giải mã. Nhánh camera kiểm tra kích thước sau OpenCV decode. | Đọc header ảnh JPG/PNG trước khi cấp phát khung, giới hạn 16 triệu pixel và kiểm tra loại ảnh thực. Test ảnh rỗng/sai/MIME sai/quá lớn trả 400/415/413. |
| P1 | Video không đọc được mẫu nào vẫn báo thành công. Số khung có thể không phản ánh ảnh đã xử lý, và metadata số khung không hữu hạn có thể ném lỗi khi ép kiểu. | Kiểm tra metadata, khung quá lớn, seek và decode. Trả 400 khi toàn bộ mẫu lỗi; trả `failed_frames` và thông báo tiếng Việt khi chỉ một phần lỗi. |
| P1 | Preview camera thiếu giới hạn thời gian phản hồi. | Thêm timeout 15 giây, giữ hủy request khi tắt/rời trang. Playwright thử timeout với đồng hồ rút ngắn và kiểm tra giải phóng MediaStreamTrack. |
| P2 | Tra trạng thái đăng ký trong loop của mỗi lần OCR video lặp truy vấn. | Gom biển duy nhất rồi truy vấn một lần. Pytest đo một truy vấn đăng ký khi hai khung trả cùng biển. |
| P3 | Chuẩn hóa biển và import models có đoạn lặp; README ghi sai OCR đang dùng. | Dùng hàm chuẩn hóa chung trên parking, vehicles, video và tìm lịch sử. Dọn import dư, chỉnh README thành EasyOCR. |
| P3 | `h origin main` là đầu ra thống kê Git có mã màu ANSI, không có điểm gọi. | Xóa tệp văn bản tracked sau khi kiểm tra. Checkpoint và HEAD còn đủ để đối chiếu. |

## Kết quả kiểm thử

| Bộ kiểm tra | PASS | FAIL | SKIP | Phạm vi |
|---|---:|---:|---:|---|
| Pytest 9.2.0 | 38 | 0 | 0 | 26 subtest thành công, gồm kiểm tra từng operation có JWT. |
| Playwright Edge | 10 | 0 | 0 | Desktop 1440 px, tablet 820 px, mobile 390 và 320 px. API fixture được chặn trước cổng backend thật. |
| Bảng nghiệm thu | 32 | 0 | 4 | Các dòng là mục kiểm thử và có thể dùng cùng bằng chứng pytest, browser hoặc đo thật. |

Baseline có 27 test unittest. Các kiểm tra cuối gồm Oxlint, Vite production build, compile 36 tệp Python, import FastAPI và OpenAPI. Browser kiểm tra đúng/sai đăng nhập, JWT hết hạn, đăng xuất, Admin/Staff, dashboard, upload và preview, phát video tới timestamp, xác nhận camera, các modal, phân trang, bộ lọc và các trạng thái lỗi. Không ghi nhận lỗi JavaScript hoặc lỗi console ngoài các phản hồi HTTP thất bại được dựng riêng cho ca âm. Xem chi tiết trong [bảng kiểm thử](TEST_CASES.md).

### API từ OpenAPI

| Module | Method và đường dẫn | Quyền |
|---|---|---|
| Hệ thống | `GET /`, `GET /api/health` | Công khai |
| Xác thực | `POST /api/auth/login` | Công khai |
| Xác thực | `GET /api/auth/me` | JWT |
| Tài khoản | `GET /api/auth/users`, `POST /api/auth/users` | Admin |
| Dashboard | `GET /api/dashboard/stats` | JWT |
| Camera | `POST /api/camera/preview`, `POST /api/camera/log`, `POST /api/camera/confirm` | JWT |
| Ảnh | `POST /api/recognize` | JWT |
| Video | `POST /api/video/recognize` | JWT |
| Phương tiện | `GET /api/vehicles/` | JWT |
| Phương tiện | `POST /api/vehicles/`, `PUT /api/vehicles/{vehicle_id}`, `DELETE /api/vehicles/{vehicle_id}` | Admin |
| Lịch sử | `GET /api/history`, `GET /api/history/{history_id}/image` | JWT |
| Bãi xe | `POST /api/parking/check-in`, `POST /api/parking/check-out`, `GET /api/parking/summary`, `GET /api/parking/sessions` | JWT |

## MySQL chỉ đọc

| Bảng | Ràng buộc đã đối chiếu |
|---|---|
| users | PK id, username UNIQUE |
| vehicles | PK id, plate_number UNIQUE |
| recognition_history | PK id, vehicle_id FK → vehicles, SET NULL |
| parking_sessions | PK id, active_plate UNIQUE, vehicle_id FK → vehicles, SET NULL |

Truy vấn kiểm tra ghi nhận 0 nhóm username/biển xe/biển đang trong bãi bị trùng, 0 FK mồ côi, 0 vai trò sai và 0 lượt bãi bất nhất. Các ảnh liên kết từ lịch sử còn trên đĩa trong thư mục uploads. Dashboard và bãi xe trả thống kê trong phép kiểm tra đọc.

`EXPLAIN` quan sát `active_plate` dùng index range. Lọc lịch sử theo ngày đang gắn với scan index PK. Tra cứu `image_path` dùng full scan. Đây là hạng mục theo dõi khi lịch sử tăng, cần đánh giá migration và chi phí index bằng bản sao dữ liệu trước khi áp dụng.

## YOLO và EasyOCR

### Đo lại detector

22 ảnh ô tô thật từ test giữ riêng khỏi fine-tune. Điều kiện đo CPU, `imgsz=640`. Thống kê mAP/Precision/Recall từ Ultralytics. Cột độ trễ chỉ gồm inference detector cho một ảnh.

| Model | Precision | Recall | mAP50 | mAP50–95 | Trung bình | P95 |
|---|---:|---:|---:|---:|---:|---:|
| `ai/models/license_plate.pt` | 99,75% | 100,00% | 99,50% | 57,32% | 30,54 ms | 33,13 ms |
| `data/results/plate_yolo/training/kaggle-pilot-320/weights/best.pt` | 86,22% | 85,37% | 88,32% | 47,05% | 40,33 ms | 51,77 ms |

Ở conf 0,25 và IoU ghép 0,5, production có 22 TP, 1 FP, 0 FN; fine-tune có 21 TP, 9 FP, 1 FN. Nhóm nghiêng 9 ảnh ghi nhận 0 FP ở production và 5 FP ở fine-tune. Nhóm biển nhỏ 3 ảnh ghi nhận 3 TP ở cả hai, thêm 1 FP ở fine-tune. Mẫu thiếu sáng chỉ có 1 ảnh, cả hai tìm được biển. Trên validation riêng 11 xe máy hai dòng, production có 2 TP, 2 FP, 9 FN; fine-tune có 0 TP, 3 FP, 11 FN. Các nhóm điều kiện có thể giao nhau; tập xe máy là chẩn đoán validation. Nguồn pretrain của production chưa đủ thông tin để xác nhận tập test độc lập với model đó.

Checkpoint production vẫn có SHA-256 `2D95861825BB4184404344C9CF809F40FD31DBA785FE54E8BA5B9A3583789822`. Giữ production theo kết quả. Lượt audit không huấn luyện model.

### Đo lại OCR

| Nhóm có văn bản chuẩn | Crop | Exact | CER |
|---|---|---:|---:|
| 16 ô tô một dòng | YOLO production 640 | 0/16 | 30,47% |
| 16 ô tô một dòng | Nhãn thủ công | 0/16 | 28,13% |
| 11 xe máy hai dòng | YOLO production 640 | 1/11 | 83,33% |
| 11 xe máy hai dòng | Nhãn thủ công | 9/11 | 3,33% |

Kết quả xe máy cho thấy việc tìm đúng khung ảnh hưởng lớn. Các lỗi ký tự trên ảnh ô tô vẫn còn khi đưa crop thủ công vào EasyOCR. Clip lặp cùng một ảnh tạo 2 chuỗi OCR sau 2 mẫu; gộp theo chuỗi chỉ loại được bản ghi có cùng chuỗi. Vì vậy màn hình lưu nhận diện vẫn cần hiển thị ảnh để nhân viên đối chiếu trước khi xác nhận xe vào/ra.

### Tốc độ theo luồng

YOLO và EasyOCR thật qua FastAPI TestClient, SQLite tạm, 3 lần đo sau lần đầu. Trung vị là khoảng 222,89 ms với ảnh, 223,85 ms với camera preview và 480,91 ms với video MP4 6 giây lấy 2 khung. Đây là số đo cục bộ của lượt audit, gồm chi phí request, xử lý hình và trả kết quả. Đo bằng webcam tích hợp DirectShow trả một khung 640×480, xử lý CPU lần đầu 3.655 ms, 0 phát hiện trong cảnh thử. Ca webcam vật lý kiểm tra khung hình và tích hợp AI trong bộ nhớ.

## Tệp thay đổi và dọn dẹp

| Tệp | Nội dung |
|---|---|
| `README.md`, `backend/requirements.txt` | Sửa OCR production trong tài liệu, bổ sung các pin backend và UTF-8 cho danh sách. |
| `backend/app/core/security.py`, `backend/app/api/auth.py` | Xử lý hash không hợp lệ và phản hồi đăng nhập thống nhất. |
| `backend/app/main.py`, `backend/app/services/recognition_images.py` | Lỗi DB, ẩn dữ liệu nhạy cảm trong validation, đọc header ảnh, chuẩn hóa tìm lịch sử. |
| `backend/app/api/camera.py`, `backend/app/api/video.py` | Giới hạn pixel camera/video, báo lỗi mẫu, gom truy vấn đăng ký. |
| `backend/app/api/parking.py`, `backend/app/api/vehicles.py`, `backend/app/models/tables.py` | Chuẩn hóa biển và dọn import, giữ các ràng buộc ORM hiện có. |
| `frontend/src/CameraRecognition.jsx`, `frontend/src/VideoRecognition.jsx` | Timeout và thông báo frame không xử lý được. |
| `backend/tests/test_camera_parking.py`, `backend/tests/test_api_contract.py` | Fixture SQLite có FK, kiểm thử OpenAPI, JWT, RBAC, media, lịch sử, bãi xe và mất kết nối DB. |
| `docs/PROJECT_AUDIT_REPORT.md`, `docs/TEST_CASES.md` | Báo cáo và ma trận kiểm thử. |

Tệp duy nhất xóa trong lượt này là `h origin main`, đầu ra thống kê Git. Hai CSS `Vehicles.css` và `VideoRecognition.css` đã ở trạng thái xóa tại checkpoint trước audit. Quét các tên tệp đang theo dõi và tệp chuẩn bị đưa vào Git, lịch sử tên `.env` và các mẫu token/khóa phổ biến cho 0 kết quả khớp. Kết quả quét mẫu có phạm vi giới hạn.

### Đề xuất dọn dẹp cần duyệt

- Asset mẫu `frontend/src/assets/{hero.png,react.svg,vite.svg}` và `frontend/public/icons.svg` chưa có tham chiếu trong code, entrypoint hoặc tài liệu rà soát. Giữ asset theo quy tắc bảo toàn ảnh.
- `ocr_error.txt` là log đã ignore, không thấy điểm đọc trong code hiện tại. Vẫn giữ để người dùng xác định nhu cầu lưu vết.
- `backend/requirements.txt` là bản freeze khá rộng. `agent-detector` và `detect-installer` do `fastapi-cloud-cli` kéo theo; `httpx2` có liên hệ với stack FastAPI/Starlette; các package OpenCV có phụ thuộc từ EasyOCR và Ultralytics. Chỉ nên thu gọn bằng danh sách phụ thuộc trực tiếp và kiểm tra cài mới riêng. Lượt này giữ các pin đã tương thích với venv hiện có.

## Việc còn lại trước demo

1. Đo webcam vật lý với biển thật đã ghi nhãn. Lượt audit webcam chỉ lấy một khung tại cảnh kiểm tra. Dùng thêm ảnh tối, nghiêng và biển nhỏ có đủ số mẫu, bao gồm cả ô tô và xe máy từ camera đích.
2. Lặp bài test ghi đồng thời trên MySQL thử nghiệm riêng. Production đã được kiểm tra READ ONLY; khóa dòng và tranh chấp thực tế của MySQL cần fixture ghi riêng.
3. Tái tạo venv sạch nếu demo trên máy khác và kiểm tra wheel PyTorch phù hợp CPU/GPU. Lượt này xác minh pin bổ sung và ứng dụng chạy trong venv đang dùng. Frontend hiện mặc định dùng API ở `127.0.0.1:8000`, giao diện mobile được kiểm tra bằng kích thước viewport trên cùng máy.
4. Khi dữ liệu lịch sử tăng, đo lại `EXPLAIN` và độ trễ trước khi đề xuất index ngày nhận diện và đường dẫn ảnh. Dùng database thử để duyệt chi phí migration.

Bằng chứng cục bộ trong `data/results/project-audit/` gồm báo cáo MySQL chỉ đọc, danh sách OpenAPI, phép thử API với model thật, kết quả theo nhóm ảnh và ảnh màn hình Playwright từ fixture. Số liệu detector chi tiết ở `data/results/plate_yolo/project-audit-test-640/comparison.csv`. Số liệu OCR ở `data/results/alpr/project-audit-ocr-640.json`.
