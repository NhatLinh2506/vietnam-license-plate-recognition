# Bảng kiểm thử dự án

Ngày kiểm thử 2026-11-28 theo giờ Việt Nam. Có **32 PASS, 0 FAIL, 4 SKIP** trong bảng nghiệm thu. Số dòng này tính theo mục kiểm thử, còn pytest có 38 test và 26 subtest.

- Ghi dữ liệu của kiểm thử API dùng SQLite tạm. Browser dùng Vite và Edge với API fixture chặn mọi request tới cổng backend thật.
- MySQL đang sử dụng chỉ được truy vấn đọc. Phần webcam vật lý lấy một khung hình và xử lý trong bộ nhớ.
- PASS ở các dòng AI xác nhận phép đo đã chạy. Số đo độ chính xác và giới hạn mẫu có trong [báo cáo audit](PROJECT_AUDIT_REPORT.md).

| ID | Chức năng | Các bước kiểm thử | Kết quả mong đợi | Kết quả thực tế | Trạng thái |
|---|---|---|---|---|---|
| AUTH-01 | Đăng nhập đúng/sai | Gửi tài khoản SQLite hợp lệ, sai mật khẩu, tên vắng và hash cũ hỏng | 200 cho đúng; 401 dùng cùng thông báo cho lỗi | Pytest xác nhận; giao diện hiển thị trạng thái đang đăng nhập và lỗi | PASS |
| AUTH-02 | JWT và đăng xuất | Gửi JWT hết hạn, sai, user không tồn tại; bấm đăng xuất trên mobile | 401 Bearer và trở về đăng nhập | Pytest + Playwright Tablet/Mobile | PASS |
| AUTH-03 | Admin/Staff | Staff gọi danh sách và tạo tài khoản; Admin tạo Staff, thử trùng và xem danh sách | 403 Staff, 201 khi tạo, 409 khi trùng; response chỉ có trường công khai | Pytest đúng quyền và trường trả về | PASS |
| AUTH-04 | Mật khẩu trong 422 | Admin gửi mật khẩu fixture ngắn hơn 12 ký tự | 422 giữ thông tin trường lỗi, loại giá trị nhập bí mật | Tái hiện lộ trước sửa; Pytest xác nhận phản hồi sau sửa đã được lọc | PASS |
| API-01 | OpenAPI và JWT | Import app; lấy schema, gọi từng operation cần JWT từ client ẩn danh | 22 operations; 19 có JWT và trả 401 khi thiếu token | Schema FastAPI + 19 subtest request thực | PASS |
| API-02 | MySQL không phản hồi | Thay dependency session bằng fixture ném OperationalError | 503 với thông báo chung | Pytest kiểm tra status và nội dung lỗi nội bộ không xuất hiện | PASS |
| DASH-01 | Dashboard và biểu đồ | Gọi stats cùng summary; xem KPI từ hai nguồn fixture, đối chiếu truy vấn thật chỉ đọc | Hiện đúng số xe, số nhận diện, tổng lượt và chuỗi 7 ngày | Pytest, Playwright và MySQL READ ONLY xác nhận | PASS |
| CAM-01 | Webcam và xin quyền | Dùng Edge với webcam giả, bật camera từ giao diện | Hiện video và phát request ảnh có JWT | Playwright nhận frame và ảnh crop; quyền trang với thiết bị thật nằm ở CAM-06 | PASS |
| CAM-02 | Camera tuần tự/chống trùng | Để 3 lần đọc giống nhau đi qua API fixture rồi bấm xác nhận ra | Có một lượt log, một xác nhận; tối đa một preview đồng thời | Playwright ghi max active preview = 1; backend giữ một history ID | PASS |
| CAM-03 | Giải phóng stream | Tắt camera; bật lại rồi chuyển trang | MediaStreamTrack ở trạng thái ended trong cả hai trường hợp | Playwright đo track trên video | PASS |
| CAM-04 | Camera lỗi, timeout và xác nhận bị từ chối | Tạo preview chậm, webcam vắng hoặc bị từ chối quyền; thử xác nhận xe ra lúc xe chưa vào | UI báo đúng nguyên nhân; API 404 và ảnh đã log còn xem được | Playwright kiểm tra cả ba tình huống camera; Pytest kiểm tra 404 và byte ảnh | PASS |
| CAM-05 | Camera → lịch sử → bãi | Gửi frame, lưu log, xác nhận vào và mô phỏng lỗi DB khi chèn lịch sử | Preview đọc; lịch sử giữ đúng một ảnh; giao dịch lỗi hoàn tác | Pytest kiểm tra replay, token theo tài khoản/ảnh, rollback và dọn ảnh tạm | PASS |
| CAM-06 | Webcam vật lý | Mở Integrated Camera bằng DirectShow, lấy một khung hình rồi giải phóng | AI xử lý được một khung hình trong bộ nhớ | 640×480; success, 0 phát hiện; chỉ xuất số liệu tổng hợp | PASS |
| IMG-01 | JPG/JPEG/PNG và preview | Gửi 3 đuôi hợp lệ; kéo thả ảnh trong UI; mở kết quả | Ảnh hợp lệ, có biển, bbox và độ tin cậy khi AI phát hiện | Pytest, Playwright; API thật xử lý JPEG và phát hiện 1 biển | PASS |
| IMG-02 | Ảnh trống, sai định dạng, quá lớn | Gửi ảnh rỗng, file giả ảnh, MIME không khớp, body >10 MB và ảnh vượt ngưỡng pixel fixture | 400/415/413 đúng trường hợp trước khi gọi AI | Pytest kiểm tra cả ảnh upload và camera với ảnh vượt ngưỡng | PASS |
| IMG-03 | Không có biển | Gửi ảnh với kết quả AI rỗng trong fixture | HTTP 200, zero plates, lịch sử rỗng | Pytest kiểm tra API; Playwright hiển thị “Không phát hiện biển số” | PASS |
| VID-01 | MP4, preview, timestamp | Phát MP4 fixture trên Edge; nhận diện clip thật 6 giây từ ảnh mẫu trong SQLite | Có ảnh kết quả, truy cập thời điểm, 2 mẫu trên clip thật | Playwright xác nhận seek; API thật 200, 2 frame đã xử lý | PASS |
| VID-02 | Giới hạn codec, tải và thời lượng | Gửi sai loại, gửi vượt ngưỡng mock, video >60 giây, FPS hoặc frame count lỗi | 415/413/400 theo điều kiện | Pytest; lỗi đọc frame không phát sinh kết quả giả | PASS |
| VID-03 | Video xử lý một phần và chống trùng | Mô phỏng 3 sample với 1 mẫu lỗi, 2 đọc cùng chuỗi | Phản hồi 2 thành công, 1 lỗi, 1 biển; một truy vấn đăng ký | Pytest đo một truy vấn; UI báo số frame lỗi | PASS |
| VEH-01 | CRUD, tìm kiếm và chuẩn hóa | Admin tạo/sửa/xóa xe fixture; chuẩn hóa biển; thử nhập và trùng | 201/200/204 thành công; 422/409 cho dữ liệu sai | Pytest và Playwright; modal hủy xóa rồi xác nhận xóa | PASS |
| VEH-02 | Quyền Staff và FK | Staff mở danh sách và thử ghi; Admin xóa đăng ký một xe mẫu đang trong bãi | Staff xem được, ghi bị 403; lượt bãi còn và FK chuyển NULL | Pytest kiểm tra xóa trên SQLite có FK; Playwright và schema MySQL khớp quyền/ràng buộc | PASS |
| HIST-01 | Lịch sử, lọc ngày và phân trang | Tạo bản ghi thử, tìm biển có dấu, chọn ngày và phân trang | Bộ lọc đúng, phạm vi đảo trả 400, trang sau hiện | Pytest và Playwright đã chạy | PASS |
| HIST-02 | Ảnh có JWT, xem chi tiết và lỗi | Mở ảnh bảo vệ; trả 404 có kiểm soát rồi thử lại; đóng hộp thoại | JWT trên request, ảnh tải sau thử lại, modal đóng được | Pytest so đúng byte ảnh; Playwright kiểm tra modal và lỗi API | PASS |
| PARK-01 | Vào/ra, trùng và thời điểm | Vào xe, thử vào trùng, ra xe có lượt và xe chưa vào | 201/200 đúng, 409 trùng, 404 xe chưa vào; giờ ra ≥ giờ vào | Pytest và Playwright kiểm tra số xe và bộ lọc trạng thái | PASS |
| PARK-02 | Dữ liệu bãi MySQL | READ ONLY trên trạng thái, thời điểm và UNIQUE active_plate | Số trong bãi khớp trạng thái và không có bản ghi bất nhất | 1 xe trong bãi, 6 lượt gửi tổng cộng và 5 lượt hoàn tất; 0 sai trạng thái | PASS |
| UI-01 | Điều hướng và responsive | Đi qua các module tại 1440, 820, 390 và 320 px, kiểm tra tràn ngang, theme, menu | Điều khiển và nội dung truy cập được, theme lưu ổn định | 10 nhóm Playwright qua; không có lỗi JS hoặc console ngoài lỗi tải fixture dự kiến | PASS |
| AI-01 | YOLO checkpoint | Đo lại cả hai model trên 22 ảnh ô tô thật ở 640 | Có Precision, Recall, mAP và CPU latency trên cùng tập | mAP50 production 99,50%; fine-tune 88,32% | PASS |
| AI-02 | Ứng xử theo điều kiện ảnh | Đo TP/FP/FN ở 0,25 trên các nhóm thiếu sáng, nghiêng, biển nhỏ và xe máy hai dòng | Có số liệu phân nhóm, ghi rõ kích thước mẫu và split | Đo 1 thiếu sáng, 9 nghiêng, 3 nhỏ trong test; 11 xe máy thuộc validation | PASS |
| AI-03 | Exact/CER có văn bản chuẩn | Chạy EasyOCR trên 16 biển một dòng và 11 biển hai dòng tại 640 | Chỉ tính theo nhãn đọc bằng mắt | 0/16 và CER 30,47%; 1/11 và CER 83,33% từ khung YOLO | PASS |
| AI-04 | Độ chính xác webcam với biển chuẩn | Đưa biển thật đã biết vào camera vật lý | Tính exact trên biển mục tiêu có nhãn | Đã đọc khung hình ở CAM-06; không có biển có nhãn đặt trước camera trong phiên | SKIP |
| DB-01 | Ràng buộc và ảnh lịch sử | Inspect PK/FK/index; đếm trùng, vai trò sai, orphan, ảnh thiếu và EXPLAIN | Các kiểm tra nhất quán bằng 0; có dữ liệu kế hoạch truy vấn | MySQL READ ONLY đủ 4 bảng; tất cả 26 ảnh liên kết tồn tại | PASS |
| DB-02 | Race ghi trên MySQL | Chạy hai giao dịch check-in/check-out đồng thời trên MySQL thử riêng | Ràng buộc và khóa dòng xử lý nhất quán | SQLite đã kiểm tra transaction; chưa có MySQL test riêng cho ghi đồng thời | SKIP |
| REL-01 | Lint, build, compile và pytest | Chạy lệnh chuẩn project, compile source, import app, chạy pytest | Hoàn tất và trả exit 0 | Oxlint, Vite, 36 Python file, 38 tests và 26 subtests | PASS |
| REL-02 | ESLint | Tìm lệnh và cấu hình ESLint của repo | Chạy đúng lint được cấu hình | Repo cấu hình Oxlint, đã chạy tại REL-01 | SKIP |
| REL-03 | Cài mới toàn bộ môi trường | Tạo Python sạch và tái tạo toàn bộ CPU/GPU stack | Giải được mọi pin và chọn đúng PyTorch index | Đã dry-run 4 dependency bổ sung và pip check venv hiện có; chưa cài lại toàn bộ stack | SKIP |
| REL-04 | Git, dữ liệu và trọng số | Kiểm tra checkpoint, git diff --check, tên tệp nhạy cảm, mẫu secret và SHA-256 | Giữ dữ liệu, có bản sao nguồn, model production giữ nguyên hash | Bản sao 34 file chưa theo dõi; quét tên/mẫu và đối chiếu hash model | PASS |
