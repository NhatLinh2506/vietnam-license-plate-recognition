# Frontend Plate AI

Giao diện tiếng Việt cho hệ thống nhận diện biển số và quản lý bãi xe. Frontend dùng **React 19, Vite 8, JavaScript, CSS và Lucide**. FastAPI xử lý nhận diện YOLO/EasyOCR, xác thực và dữ liệu MySQL. Hướng dẫn cài đầy đủ nằm ở [README của dự án](../README.md#cai-dat).

## Chạy trên Windows

1. Cài Node.js 22 từ **22.12** hoặc Node.js 24. npm đi kèm Node.js.
2. Khởi động FastAPI ở cổng **8000** và chuẩn bị tài khoản đăng nhập theo [hướng dẫn cài đặt dự án](../README.md#cai-dat). Kiểm tra API trước khi mở giao diện.

   ```powershell
   Invoke-RestMethod http://127.0.0.1:8000/api/health
   ```

3. Mở một terminal PowerShell khác ở thư mục gốc repo.

   ```powershell
   Set-Location frontend
   npm.cmd ci
   npm.cmd run dev -- --host localhost --port 5173 --strictPort
   ```

   `Set-Location` chuyển vào thư mục frontend. `npm.cmd ci` cài theo lockfile. Lệnh cuối chạy Vite và báo lỗi ngay nếu cổng 5173 đang bận. Dùng `npm.cmd` để chạy npm trong PowerShell khi chính sách thực thi chặn `npm.ps1`.

4. Mở [http://localhost:5173](http://localhost:5173) và đăng nhập bằng tài khoản đã tạo ở bước 2.

Địa chỉ API mặc định là `http://127.0.0.1:8000`, được khai báo trong [src/api.js](src/api.js). Nếu đổi địa chỉ API, cập nhật `API_BASE` rồi chạy lại dev hoặc build. Nếu đổi địa chỉ mở giao diện, đối chiếu danh sách origin được FastAPI cho phép trong [backend/app/main.py](../backend/app/main.py). Cấu hình hiện tại cho phép `http://localhost:5173` và `http://127.0.0.1:5173`.

## Các màn hình

| Màn hình | Thành phần | Thao tác |
|---|---|---|
| Đăng nhập | [Login.jsx](src/Login.jsx) | Đăng nhập bằng tên người dùng và mật khẩu. |
| Tổng quan · `#dashboard` | [Dashboard.jsx](src/Dashboard.jsx) | Xem thống kê từ backend, biểu đồ theo ngày và hoạt động gần đây. |
| Camera trực tiếp · `#camera` | [CameraRecognition.jsx](src/CameraRecognition.jsx) | Chọn cổng, mở camera, xem ảnh biển số, lưu nhận diện và xác nhận xe vào/ra. |
| Nhận diện từ ảnh · `#recognize` | [ImageRecognition.jsx](src/ImageRecognition.jsx) | Kéo thả ảnh JPG/PNG tối đa 10 MiB. Xem ảnh có khung phát hiện, biển số và độ tin cậy YOLO. |
| Nhận diện video · `#video` | [VideoRecognition.jsx](src/VideoRecognition.jsx) | Gửi MP4 tối đa 100 MiB và 60 giây. Mở kết quả tại thời điểm phát hiện trong video. |
| Quản lý phương tiện · `#vehicles` | [Vehicles.jsx](src/Vehicles.jsx) | Tìm phương tiện. Admin có quyền thêm, sửa và xóa. |
| Lịch sử nhận diện · `#history` | [History.jsx](src/History.jsx) | Lọc theo biển số và khoảng ngày, mở ảnh nhận diện. |
| Quản lý bãi xe · `#parking` | [Parking.jsx](src/Parking.jsx) | Xem xe trong bãi, lượt vào/ra và ghi nhận theo biển số. |

### Ghi nhận xe từ camera

1. Mở **Camera trực tiếp**, chọn cổng vào hoặc cổng ra, bật camera và cấp quyền.
2. Đối chiếu biển đọc được với ảnh cắt. Khi ba lần đọc liên tiếp trùng nhau và kết quả đủ điều kiện, ứng dụng gửi yêu cầu lưu lịch sử. Có thể bấm **Lưu nhận diện** khi nút này xuất hiện.
3. Bấm **Xác nhận xe vào** hoặc **Xác nhận xe ra** để cập nhật phiên bãi. Kiểm tra kết quả trong **Quản lý bãi xe** và **Lịch sử nhận diện**.

Các thao tác lần lượt dùng `/api/camera/preview`, `/api/camera/log` và `/api/camera/confirm`. Xem tham số và mã lỗi trong [hướng dẫn API](../docs/API_GUIDE.md).

## Cấu trúc mã giao diện

| Tệp | Vai trò |
|---|---|
| [main.jsx](src/main.jsx) và [App.jsx](src/App.jsx) | Khởi tạo React, quản lý phiên đăng nhập, chọn màn hình và bật chế độ sáng/tối. |
| [navigation.js](src/navigation.js) | Khai báo nhóm sidebar, nhãn và điều hướng theo hash. |
| [AppLayout.jsx](src/components/AppLayout.jsx) | Sidebar, topbar, menu màn hình nhỏ và trạng thái API. |
| [api.js](src/api.js) | `apiFetch()` gắn JWT. `readJson()` xử lý phản hồi JSON, lỗi API và body rỗng của mã 204. |
| [useApiResource.js](src/useApiResource.js) và [useMediaRecognition.js](src/useMediaRecognition.js) | Tải dữ liệu, quản lý trạng thái chờ/lỗi và gửi ảnh hoặc video. |
| [MediaUpload.jsx](src/components/MediaUpload.jsx) và [ProtectedImage.jsx](src/ProtectedImage.jsx) | Kéo thả tệp và tải ảnh lịch sử có JWT. |
| [index.css](src/index.css), [App.css](src/App.css), [ui.jsx](src/components/ui.jsx) và [ui.css](src/components/ui.css) | Biến màu, bố cục và thành phần dùng chung như nút, bảng, badge, hộp thoại, trạng thái tải và lỗi. |

JWT và vai trò được lưu trong `sessionStorage`. Khi API trả 401 cho phiên hiện tại, ứng dụng xóa phiên và trở về trang đăng nhập. FastAPI thực thi quyền Admin/Staff. Tùy chọn sáng/tối được lưu riêng trong `localStorage`.

## Kiểm tra và build

Chạy từ thư mục `frontend`.

```powershell
npm.cmd run lint
npm.cmd run build
```

Lệnh đầu kiểm tra mã bằng Oxlint. Lệnh sau tạo bản build trong `dist/`. Để mở thử bản build với API cục bộ, dừng dev server ở cổng 5173 rồi chạy lệnh sau.

```powershell
npm.cmd run preview -- --host localhost --port 5173 --strictPort
```

Mở lại [http://localhost:5173](http://localhost:5173). Kiểm tra đăng nhập, điều hướng, chế độ tối, bố cục mobile và các trạng thái tải hoặc lỗi khi dùng ảnh, video và camera. Dùng dữ liệu thử khi thực hiện thao tác ghi. Các ca chi tiết nằm trong [bảng kiểm thử dự án](../docs/TEST_CASES.md).

## Xử lý lỗi thường gặp

| Triệu chứng | Cách kiểm tra |
|---|---|
| Giao diện báo API ngoại tuyến | Kiểm tra FastAPI đang chạy và gọi `/api/health` ở cổng 8000. |
| Trình duyệt báo CORS hoặc Vite báo cổng bận | Kiểm tra URL trên thanh địa chỉ và giữ cổng 5173. Dừng tiến trình dev hoặc preview đang chiếm cổng trước khi thử lại. |
| Đăng nhập lại sau một thao tác | Kiểm tra mã 401 trong DevTools → Network. Đăng nhập lại nếu JWT đã hết hạn. |
| Không có nút sửa hoặc xóa xe | Kiểm tra vai trò ở topbar. Các thao tác thay đổi danh mục xe cần tài khoản Admin. |
| Không mở được camera | Dùng trình duyệt hỗ trợ camera trên localhost hoặc HTTPS. Cấp quyền camera cho trang, tải lại nếu được yêu cầu, rồi đóng ứng dụng khác đang giữ thiết bị. |
| Camera đọc được biển nhưng xe chưa hiện trong bãi | Kiểm tra biển số, chọn đúng cổng và bấm nút xác nhận xe vào/ra. Mở lịch sử để kiểm tra bản ghi nhận diện. |
| Video mở được nhưng thiếu kết quả | Đối chiếu giới hạn tệp, thời lượng và số khung xử lý. Backend phân tích các khung lấy mẫu. |

[Quay lại tài liệu dự án](../README.md).
