# Hướng dẫn API

Tài liệu dùng phiên source của [README](../README.md). Mở [Swagger](http://127.0.0.1:8000/docs) hoặc [OpenAPI](http://127.0.0.1:8000/openapi.json) để đối chiếu backend đang chạy. Biển số, ID, ngày và tên tài khoản dưới đây là ví dụ. Chuỗi JWT và Base64 là placeholder. Dùng schema demo cho request ghi.

## Xác thực và tài khoản

Trong Swagger, bấm **Authorize**, nhập tài khoản ứng dụng, rồi mở operation → **Try it out**. Với API yêu cầu JWT, header là `Authorization: Bearer <access_token>`. API quản trị yêu cầu role Admin, kiểm tra qua `GET /api/auth/me`. `confirmation_token` của camera là trường multipart riêng; request vẫn cần access token.

| HTTP và endpoint | Quyền và mục đích | Request | Thành công và response mẫu | Lỗi thường gặp |
|---|---|---|---|---|
| `GET /` | Công khai; thông điệp API | — | 200 `{"message":"License Plate Recognition API"}` | Lỗi kết nối nếu server chưa chạy |
| `GET /api/health` | Công khai; xác nhận tiến trình trả lời | — | 200 `{"status":"ok"}` | Lỗi kết nối nếu server chưa chạy |
| `POST /api/auth/login` | Công khai; cấp token | Form URL-encoded `username` và `password` | 200 `{"access_token":"JWT_MINH_HOA","token_type":"bearer","expires_in":3600,"username":"demo-admin","role":"admin"}` | 401 sai tài khoản; 422 thiếu trường |
| `GET /api/auth/me` | JWT; xem user hiện tại | — | 200 `{"id":1,"username":"demo-admin","role":"admin"}` | 401 thiếu/sai/hết hạn token |
| `GET /api/auth/users` | Admin; liệt kê user | — | 200 `[{"id":2,"username":"demo-staff","role":"staff"}]` | 401, 403 |
| `POST /api/auth/users` | Admin; tạo Staff | JSON `username` 3–50 ký tự thuộc chữ/số/dấu chấm/gạch dưới/gạch nối và `password` 12–128 ký tự | 201 `{"id":2,"username":"demo-staff","role":"staff"}` | 401, 403, 409 trùng, 422 sai trường |
| `GET /api/dashboard/stats` | JWT; thống kê nhận diện | — | 200, ví dụ bên dưới | 401; lỗi DB có thể trả 503 |

### Dashboard 200

```json
{
  "total_vehicles": 1,
  "total_recognitions": 1,
  "today_recognitions": 1,
  "review_needed": 0,
  "by_day": [
    {"date":"2026-11-23","count":0},
    {"date":"2026-11-24","count":0},
    {"date":"2026-11-25","count":0},
    {"date":"2026-11-26","count":0},
    {"date":"2026-11-27","count":0},
    {"date":"2026-11-28","count":0},
    {"date":"2026-11-29","count":1}
  ],
  "recent": [
    {"id":7,"plate_number":"51A12345","confidence":0.91,"recognized_at":"2026-11-29T08:30:00","linked_vehicle":true}
  ]
}
```

`by_day` có bảy phần tử và `recent` tối đa năm. `linked_vehicle` dựa vào khóa ngoại. `review_needed` đếm biển trống, `UNKNOWN` hoặc confidence dưới 0,5.

## Nhận diện ảnh, video và camera

| HTTP và endpoint | Quyền và mục đích | Multipart body | Thành công và response | Lỗi thường gặp |
|---|---|---|---|---|
| `POST /api/recognize` | JWT; nhận diện ảnh, ghi lịch sử khi có khung | `file` JPEG/PNG ≤10 MiB và ≤16 triệu pixel | 200 kết quả ảnh | 400 ảnh rỗng/hỏng; 413 quá giới hạn; 415 sai loại; 500 lỗi lưu |
| `POST /api/video/recognize` | JWT; lấy mẫu clip và đọc biển | `file` tên .mp4, MIME `video/mp4` hoặc `application/octet-stream`, tối đa 100 MiB và 60 giây | 200 kết quả video | 400 clip/mẫu không đọc được hoặc vượt thời lượng; 413 quá giới hạn; 415 sai loại |
| `POST /api/camera/preview` | JWT; đọc ảnh và tạo mã xác nhận | `file` JPEG/PNG ≤5 MiB và ≤16 triệu pixel | 200 khung cắt và mã xác nhận | 400 ảnh hỏng/rỗng; 413; 415 |
| `POST /api/camera/log` | JWT; lưu nhận diện, chưa xác nhận bãi | `file` và `confirmation_token` từ preview | 201 `{"history_id":7}` | 400 mã hết hạn/ảnh hoặc user không khớp; 409 lưu trùng trong lúc xử lý; 500 lỗi lưu |
| `POST /api/camera/confirm` | JWT; xác nhận xe vào/ra và liên kết lịch sử | `file`, `confirmation_token`, `direction` nhận `IN` hoặc `OUT` | 201 `history_id` và `session` theo mẫu bãi xe | 400 mã/ảnh lỗi; 404 ra khi chưa có phiên; 409 trùng; 422 sai hướng; 500 lỗi lưu |

Mọi endpoint có JWT có thể trả 401. Mã xác nhận hết hạn khoảng 5 phút, khớp tài khoản, MIME và **byte ảnh**. Gửi lại đúng ảnh nguồn, vì crop hoặc nén lại ảnh tạo byte khác. Gọi log cùng mã đã lưu có thể trả lại cùng ID.

**Ảnh 200**

```json
{
  "success": true,
  "total_plates": 1,
  "plates": [{"plate_number":"51A12345","confidence":0.91,"bounding_box":[120,65,225,103],"registered":true}],
  "result_image":"data:image/jpeg;base64,BASE64_MINH_HOA"
}
```

Ảnh hợp lệ có thể có `total_plates: 0` và `plates: []`. Khi detector có khung nhưng OCR trống, chuỗi trả về có thể rỗng; lịch sử ghi `UNKNOWN` cho biển.

**Video 200**

```json
{
  "success": true,
  "duration_seconds": 6,
  "sampled_frames": 2,
  "failed_frames": 0,
  "unique_plates": 1,
  "events": [
    {
      "plate_number":"51A12345",
      "confidence":0.91,
      "timestamp_seconds":1.5,
      "registered":true,
      "result_image":"data:image/jpeg;base64,BASE64_MINH_HOA"
    }
  ]
}
```

**Camera preview 200**

```json
{
  "success": true,
  "total_plates": 1,
  "valid_plates": 1,
  "plates": [
    {
      "plate_number":"51A12345",
      "confidence":0.91,
      "registered":true,
      "bounding_box":[120,65,225,103],
      "plate_image":"data:image/jpeg;base64,BASE64_MINH_HOA",
      "confirmation_token":"MA_XAC_NHAN_MINH_HOA"
    }
  ]
}
```

`total_plates` đếm khung detector; `valid_plates` đếm mục hợp lệ sau chuẩn hóa, lọc và gộp. `plate_image` có thể null.

## Phương tiện và lịch sử

| HTTP và endpoint | Quyền và mục đích | Request | Thành công và response | Lỗi thường gặp |
|---|---|---|---|---|
| `GET /api/vehicles/` | JWT; xem/tìm danh mục | Query `search` tối đa 30 ký tự; `limit` 1–500, mặc định 100 | 200 mảng vehicle | 401, 422 |
| `POST /api/vehicles/` | Admin; thêm xe | JSON vehicle bên dưới | 201 vehicle | 401/403, 409 trùng, 422 |
| `PUT /api/vehicles/{vehicle_id}` | Admin; sửa xe | ID số và JSON vehicle | 200 vehicle mới | 401/403, 404 ID không có, 409 trùng, 422 |
| `DELETE /api/vehicles/{vehicle_id}` | Admin; xóa hồ sơ | ID số, body rỗng | 204, body rỗng | 401/403, 404, 422, 500 lỗi xóa |
| `GET /api/history` | JWT; xem, lọc nhận diện | Query `search` tối đa 30 ký tự; `start_date`/`end_date` dạng YYYY-MM-DD; `limit` 1–100, mặc định 50 | 200 mảng lịch sử từ mới nhất | 400 khoảng ngày đảo, 401, 422 |
| `GET /api/history/{history_id}/image` | JWT; mở ảnh lưu | ID số | 200 binary ảnh JPEG/PNG | 401, 403 đường dẫn ngoài uploads, 404 ảnh/bản ghi mất, 422 |

JSON POST/PUT mẫu `{"plate_number":"51A-123.45","vehicle_type":"car","owner_name":null}`. Hai trường bắt buộc là `plate_number` và `vehicle_type`. Mẫu vehicle trả về của POST/PUT hoặc phần tử trong GET là `{"id":3,"plate_number":"51A12345","vehicle_type":"car","owner_name":null}`. Lấy `id` từ GET trước khi sửa hoặc xóa.

**Lịch sử 200**

```json
[
  {
    "id":7,
    "plate_number":"51A12345",
    "confidence":0.91,
    "direction":"IN",
    "recognized_at":"2026-11-29T08:30:00",
    "image_url":"/api/history/7/image"
  }
]
```

`image_url` có thể null. Khoảng ngày tính từ đầu ngày bắt đầu đến hết ngày kết thúc. Khi mở ảnh, request cần cùng JWT.

## Bãi xe

| HTTP và endpoint | Quyền và mục đích | Request | Thành công và response | Lỗi thường gặp |
|---|---|---|---|---|
| `POST /api/parking/check-in` | JWT; mở phiên | JSON `{"plate_number":"51A12345"}` | 201 `message` và `session`, ví dụ bên dưới | 401, 409 phiên trùng, 422 |
| `POST /api/parking/check-out` | JWT; đóng phiên | JSON `{"plate_number":"51A12345"}` | 200 `message: "Check-out thành công"` và `session` trạng thái `OUT` | 401, 404 chưa có phiên mở, 422 |
| `GET /api/parking/summary` | JWT; đếm xe và lượt | — | 200 `{"vehicles_inside":1,"total_sessions":2,"completed_sessions":1}` | 401; 503 khi truy vấn DB không khả dụng |
| `GET /api/parking/sessions` | JWT; xem các lượt | Query `limit` 1–500, mặc định 100 | 200 mảng session mới trước | 401, 422 |

**Check-in 201**

```json
{
  "message": "Check-in thành công",
  "session": {
    "id": 2,
    "plate_number": "51A12345",
    "vehicle_id": 3,
    "registered": true,
    "status": "IN",
    "check_in_at": "2026-11-29T08:30:00",
    "check_out_at": null
  }
}
```

Check-out giữ session ID, chuyển `status` sang `OUT` và điền thời điểm ra. Camera confirm trả `history_id` và `session` với các trường trên. Xe khách có `vehicle_id: null` và `registered: false`. Khi xóa hồ sơ đã liên kết, khóa ngoại có thể null; `registered` vẫn phản ánh trạng thái lúc vào.

## Ví dụ PowerShell

Dùng tài khoản demo. `Get-Credential` lấy thông tin từ hộp thoại cục bộ; các lệnh dưới không in token.

```powershell
$url = 'http://127.0.0.1:8000'
$loginInput = Get-Credential -Message 'Tài khoản License Plate AI demo'
$loginRequest = @{
    Uri = "$url/api/auth/login"
    Method = 'Post'
    ContentType = 'application/x-www-form-urlencoded'
    Body = @{ username = $loginInput.UserName; password = $loginInput.GetNetworkCredential().Password }
}
$login = Invoke-RestMethod @loginRequest
$authHeaders = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod "$url/api/auth/me" -Headers $authHeaders
Invoke-RestMethod "$url/api/vehicles/?limit=10" -Headers $authHeaders
```

`Invoke-RestMethod` nhận access token rồi hai GET kiểm tra role và danh sách phương tiện. Với multipart trên Windows PowerShell 5, có thể dùng curl bản đi kèm Windows. Thay đường dẫn minh họa bằng ảnh hợp lệ của bạn.

```powershell
$jpeg = (Resolve-Path -LiteralPath 'data/raw/demo.jpg').Path
curl.exe --fail-with-body --header "Authorization: $($authHeaders.Authorization)" --form "file=@$jpeg;type=image/jpeg" "$url/api/recognize"
```

`Resolve-Path` lấy đường dẫn ảnh. `--form` gửi file với MIME JPEG và tự tạo boundary. Thay bằng `image/png` khi upload PNG. Với Swagger, dùng nút **Choose File** của form. Sau khi thử xong, có thể dùng `Remove-Variable loginInput,loginRequest,login,authHeaders` để dọn biến xác thực trong terminal hiện tại.

[Quay lại README](../README.md).
