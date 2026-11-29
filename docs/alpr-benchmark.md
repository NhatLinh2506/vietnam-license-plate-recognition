# Đánh giá nhận diện biển số

## Kết quả audit

- `ai/models/license_plate.pt` tải được bằng Ultralytics 8.4.208. Đây là mô hình detect YOLOv8n với 3.011.043 tham số và một lớp `license_plate`. Benchmark ghi SHA-256 và phiên bản môi trường để đối chiếu giữa các lượt chạy.
- API ảnh, video và camera dùng chung service. Cấu hình baseline là `conf=0.25`, `imgsz=640`, CPU. Predictor của Ultralytics đang chạy NMS với IoU 0,5 và tối đa 300 khung. Các khung trả về đã được Ultralytics quy về ảnh gốc, rồi service giới hạn theo chiều rộng và chiều cao trước khi crop.
- Mã baseline phóng crop lên hai lần bằng bicubic. EasyOCR đọc tiếng Anh với chữ số, chữ hoa, dấu chấm và gạch ngang. Ghép bằng tọa độ y của góc trên bên trái có thể đảo thứ tự của các mảnh cùng hàng khi nghiêng. Script `recognize_plate.py` cũ dùng nhóm y cố định 20 px nên có cách ghép khác API. Benchmark mới dùng chính service của API làm baseline.
- Camera yêu cầu video 1280×720, gửi ảnh JPEG chất lượng 0,85 và chỉ thu nhỏ khi chiều rộng của stream vượt 1280 px. Mỗi lượt quét chờ lượt trước xong rồi nghỉ 1,8 giây. Nó lọc chuỗi theo độ dài 5–12, chọn một ứng viên theo điểm YOLO, đòi ba lần đọc trùng liên tiếp và chống ghi nhận lặp trong 30 giây. Chưa có frame webcam có nhãn để đo mức ảnh hưởng của kích thước biển số, nén JPEG hoặc dao động OCR.
- Video lấy tối đa tám khung phân bố theo thời lượng, có một bước mã hóa JPEG trước khi gọi service, và chọn kết quả đại diện theo điểm YOLO. Xe xuất hiện giữa hai khung được lấy mẫu có thể nằm ngoài phần video được xử lý.
- OpenCV giải mã được cả 945 ảnh trong `data/raw` gồm 944 JPG và một PNG. Có 939 ảnh dọc và sáu ảnh ngang, kích thước trung vị 400×644 px. Chưa tìm thấy nhãn bounding box, văn bản chuẩn hay hồ sơ quyền dùng ảnh để huấn luyện. Ảnh crop trong `data/results` là đầu ra dự đoán. Dữ liệu này chưa đủ để tính accuracy hoặc chọn cấu hình production.
- Python 3.12.0 có PyTorch 2.15.0+cpu, OpenCV 5.0.0 và EasyOCR 1.7.2. Máy có RTX 3050 Laptop GPU 4 GB, còn PyTorch trả `cuda.is_available() = False`. Các lượt đo bên dưới dùng CPU.

## Chạy ở thư mục gốc của project

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_benchmark audit --limit 0 --name audit-local
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_benchmark baseline --limit 16 --threads 4 --name baseline-cpu
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_benchmark compare --limit 16 --threads 4 --name compare-cpu
.\.venv312\Scripts\python.exe -B -m unittest discover -s ai/tests -v
```

`report.json` và `comparison.csv` nằm trong `data/results/alpr/<name>`, được Git bỏ qua. Báo cáo đo YOLO, chuẩn bị crop, OCR, mã hóa kết quả và tổng thời gian có cả giải mã đầu vào. Phép đo chạy tuần tự sau một lượt làm nóng cho mỗi cấu hình, loại thời gian đọc tệp, tải model, HTTP, MySQL và chờ giữa các lần quét camera.

`compare` thử riêng YOLO với bốn confidence từ 0,10 đến 0,25 trên ba kích thước 640, 960 và 1280. Các cấu hình OCR giữ detector baseline. Chúng thử crop có lề 5%, resize theo chiều cao giữ tỷ lệ, grayscale, CLAHE, lọc song phương, sharpen, adaptive threshold, hiệu chỉnh nghiêng khi các đường đủ dài và đồng thuận, nhóm mảnh theo hàng, tăng thử lại tương phản và beam search. Các thay đổi chuỗi OCR được đếm trên khung có IoU ít nhất 0,5 với baseline. Một chuỗi khác baseline có thể đúng hoặc sai.

### Số đo CPU trên 16 ảnh

Mẫu ngẫu nhiên dùng seed 23, bốn luồng PyTorch, 16 ảnh đọc được. Có 15 ảnh dọc và một ảnh ngang. Chiều rộng trung vị là 400 px, số khung phát hiện được ở baseline có chiều rộng trung vị 129 px. Không ảnh nào trong mẫu rộng hơn ngưỡng thu nhỏ 1280 px của camera. Mẫu này chưa đại diện cho webcam hoặc video thực.

| Cấu hình toàn pipeline | Khung YOLO | Chuỗi OCR có chữ hoặc số | Chuỗi đổi trên 14 khung tương ứng | p50 mỗi ảnh | p95 mỗi ảnh |
|---|---:|---:|---:|---:|---:|
| Baseline | 14 | 13 | — | 159,4 ms | 251,2 ms |
| Crop thích ứng | 14 | 13 | 11 | 94,9 ms | 121,6 ms |
| Crop và grayscale | 14 | 13 | 11 | 89,2 ms | 115,6 ms |
| Crop và CLAHE | 14 | 13 | 10 | 89,8 ms | 116,3 ms |
| Crop và adaptive threshold | 14 | 12 | 10 | 88,2 ms | 120,1 ms |
| Crop và ghép theo hàng | 14 | 13 | 11 | 96,5 ms | 117,6 ms |

| Cấu hình chỉ YOLO | Ảnh có khung | Số khung | p50 riêng YOLO |
|---|---:|---:|---:|
| 640, conf 0,25 | 13 | 14 | 28,3 ms |
| 640, conf 0,10 | 15 | 22 | 29,0 ms |
| 960, conf 0,25 | 14 | 21 | 54,5 ms |
| 1280, conf 0,25 | 15 | 27 | 92,1 ms |
| 1280, conf 0,10 | 15 | 40 | 91,2 ms |

Số khung là tổng đầu ra sau NMS. Chưa có ground truth để phân loại khung đúng, khung nhầm hoặc đo Precision, Recall, mAP và accuracy OCR. Kết quả benchmark đầy đủ có 23 cấu hình. Cấu hình production cần số liệu từ tập ảnh được xác minh trước khi chọn.

## Debug một ảnh

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_benchmark debug --debug-image 'data/raw/<ten-anh>.jpg' --profile ocr-rows --name debug-local
```

Thư mục `debug` chứa ảnh khung YOLO, crop gốc, crop đã xử lý, vùng từng mảnh OCR và ảnh kết quả. JSON ghi riêng điểm YOLO, điểm OCR tổng hợp theo số ký tự và gợi ý vị trí số cho các nhầm lẫn O/0, I/1, S/5, B/8. Gợi ý được đánh dấu cần xác nhận và chuỗi OCR gốc vẫn được giữ. Hình dạng phổ biến của biển số chỉ phục vụ rà soát; chuỗi ngoài mẫu, bao gồm biển đặc biệt, ở trạng thái cần kiểm tra.

## Chuẩn bị nhãn

Thêm `--draft-labels` vào lệnh audit với tên lượt chạy mới để tạo danh sách ảnh có `plates: null`. Đặt `plates: []` sau khi xác minh thủ công ảnh không có biển. Với ảnh có biển, điền danh sách `{"box": [x1, y1, x2, y2], "text": "..."}` theo pixel ảnh gốc. Dùng `text: null` nếu biết vị trí nhưng chưa xác minh được nội dung. Chạy lại với `--labels <file.json>` và `--limit 0` khi muốn đo toàn bộ ảnh đã xác minh.

Precision, Recall và TP/FP/FN dùng đối sánh một đối một ở IoU 0,5. AP dùng nội suy 101 mức recall trên các dự đoán sau NMS. Nếu có nhãn, `compare` bổ sung các lượt detector có ngưỡng 0,001 để đo đường Precision–Recall với ít dự đoán bị cắt hơn. Exact Plate Accuracy và CER tính cả biển có nhãn văn bản bị detector bỏ sót. JSON cũng có tỷ lệ đọc đúng riêng trên các khung bắt trúng và nhóm lỗi ký tự.

## PaddleOCR

Adapter tùy chọn nhận thư mục model phát hiện chữ và model đọc chữ đã có trên máy. Chạy bằng Python có PaddleOCR/PaddlePaddle 3.x với cả hai tham số `--paddle-det` và `--paddle-rec` để thêm lượt so sánh trên cùng ảnh. Runtime hiện tại chưa có Paddle nên chưa có số liệu so sánh. EasyOCR vẫn là engine mặc định của API. [Tài liệu PaddleOCR 3.x](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html)

Các lệnh benchmark và debug xử lý cục bộ, không gọi API bãi xe. Service dùng cấu hình baseline cho cả ba API; cấu hình thử nghiệm chỉ được chọn từ công cụ ngoại tuyến.

Đã chạy chín bài kiểm thử và đối chiếu payload service trước và sau refactor trên toàn bộ 16 ảnh benchmark. Từng payload và ảnh JPEG kết quả trùng nhau trên mẫu này. Lượt debug đã xuất đủ ảnh khung YOLO, crop, ảnh đã xử lý và phần đánh dấu vùng OCR.
