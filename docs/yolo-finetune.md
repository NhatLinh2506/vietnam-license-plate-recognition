# Fine-tune YOLO nhận diện biển số

## Dataset hiện có

`data/raw` có **945 ảnh đọc được** gồm 944 JPG và một PNG. Kích thước phổ biến nhất là **400×644 px** với 692 ảnh. Histogram đầy đủ nằm trong báo cáo kiểm kê. Có 80 bản dư trùng từng byte và theo pixel, còn **865 ảnh khác biệt**. Bộ lọc pHash và dHash đánh dấu bốn cặp gần trùng cần rà soát. Chưa tìm thấy tệp nhãn YOLO tương ứng, dữ liệu quyền sử dụng hay danh mục phiên chụp.

Trong mẫu ngẫu nhiên 36 ảnh, thấy 36 ô tô hoặc xe bán tải ở cả đầu và đuôi xe, gồm biển một dòng và biển hai dòng trên ô tô. Chưa thấy xe máy trong mẫu. Có hai ảnh chụp ban đêm, một ảnh thấy rõ xe ở xa và một số góc chụp xiên. Chưa xác minh được ảnh nào từ camera cố định của bãi xe. Kiểm kê độ sáng toàn khung gợi ý 152 ảnh cần rà soát vì có trung vị luma dưới 65. Chỉ số này có thể bị ảnh hưởng bởi màu xe hoặc mặt đường.

Ưu tiên bổ sung xe máy biển hai dòng và ảnh thật từ camera cổng vào/ra. Lấy các phiên độc lập ở ngày và đêm, có biển xa hoặc nhỏ, góc chéo, xe đang di chuyển và ảnh không có biển. Duy trì cả ô tô đầu/đuôi trong tập mới và rà soát tỷ lệ theo mỗi split. Hiện **0 ảnh đủ điều kiện training**. Nếu giữ toàn bộ ảnh khác biệt, cần gán nhãn 865 ảnh sau khi bỏ 80 bản sao. Bốn cặp gần trùng vẫn cần xác nhận theo nguồn.

## Cấu trúc đã tạo

```text
ai/datasets/license_plate/
├── annotations/
│   ├── labels/        # TXT cùng tên và đường dẫn tương đối với data/raw
│   └── review.csv     # trạng thái kiểm tra, quyền sử dụng và nhóm phiên chụp
├── template/
│   ├── data.yaml
│   ├── images/{train,val,test}/
│   └── labels/{train,val,test}/
└── prepared/<name>/   # bản chia sinh sau khi hoàn tất review
    ├── data.yaml
    ├── manifest.json
    ├── images/{train,val,test}/
    └── labels/{train,val,test}/
```

Từng nhãn có một dòng `0 x_center y_center width height` cho mỗi biển số, chuẩn hóa theo kích thước ảnh hiển thị. Lớp 0 là `license_plate`. Giữ ảnh trong khung cảnh gốc khi gán nhãn và vẽ quanh toàn bộ biển số. Dùng tệp TXT rỗng nếu người rà soát đã xác nhận ảnh không có biển. Có thể gán nhãn cục bộ bằng CVAT và xuất dạng **Ultralytics YOLO Detection**. [Định dạng Ultralytics](https://docs.ultralytics.com/datasets/detect) · [Định dạng xuất CVAT](https://docs.cvat.ai/docs/manual/advanced/formats/format-yolo-ultralytics/)

## Rà soát và chia tập

1. Mở `data/results/plate_yolo/raw-audit/exact-copies.csv` để thấy từng ảnh dư và ảnh đại diện. Mở `near-candidates.csv` và `groups.csv` để kiểm tra nhóm gần trùng trước khi chia.
2. Xác nhận quyền sử dụng, thêm nhãn cho ảnh sẽ giữ và điền `annotations/review.csv`. Dùng `decision=include`, `permission=approved`, `label_review=positive` hoặc `negative` và một `source_group`. Dùng cùng mã nhóm cho các frame của một video, lượt chụp liên tục hoặc cùng xe khi nhận ra được. Với bản dư hoặc ảnh không sử dụng, điền `decision=exclude` và lý do vào `note`. Khi thêm ảnh mới, bổ sung dòng tương ứng vào CSV. Các cột điều kiện nhận `yes`, `no`, `unknown` hoặc để trống.
3. Chạy audit và review để tìm lỗi TXT, lớp sai, tọa độ ngoài biên, hộp trùng hoặc thiếu tệp. Review vẽ các bounding box có trong nhãn và tạo ảnh tổng hợp tại `data/results/plate_yolo/<name>`. Dùng `--image <tên-tương-đối>` để xem một ảnh ở độ phân giải gốc.
4. Chạy split sau khi xử lý tất cả dòng. Công cụ giữ nhóm phiên chụp, bản sao và cặp gần trùng trong cùng một tập, bỏ bản dư giống pixel có nhãn nhất quán và cố gắng đạt tỷ lệ 70/15/15. Mỗi tập cần ít nhất một nhóm dương độc lập. Manifest ghi ảnh, nhóm, SHA-256 nhãn và số lượng từng điều kiện theo split. Khi chọn checkpoint hoặc điều chỉnh tham số, dùng train/val và dành test cho so sánh cuối. Cần giữ các phiên mới độc lập với dữ liệu checkpoint gốc vì nguồn huấn luyện trước đây chưa được xác minh.

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_dataset audit --name raw-audit
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_dataset review --sample --limit 36 --name review-labels
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_dataset split --name v1 --seed 23
```

## Phần cứng và huấn luyện

Máy có NVIDIA RTX 3050 Laptop GPU 4.096 MiB, driver 537.70. `nvidia-smi` hiển thị CUDA 12.2 ở mức driver. Python 3.12.0 có Ultralytics 8.4.208 và PyTorch 2.15.0+cpu, nên `torch.cuda.is_available()` là `False`. Muốn huấn luyện bằng GPU, chuẩn bị một môi trường PyTorch CUDA tương thích driver và kiểm tra lại bằng `--device-info`. [Bộ chọn cài đặt PyTorch](https://pytorch.org/get-started/locally/)

Cấu hình GPU 4 GB bắt đầu với `imgsz=640`, `batch=2`, 50 epoch và early stopping với patience 12. CPU có cấu hình smoke 5 epoch ở `imgsz=416`. Cả hai dùng `workers=0` trên Windows, augmentation mức nhẹ và tắt lật ảnh. Cấu hình chạy thử ở chế độ FP32 để tránh bước tự kiểm tra AMP bằng model bên ngoài. [Thông số huấn luyện Ultralytics](https://docs.ultralytics.com/modes/train)

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_finetune --device-info
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_finetune --name v1 --device auto
# Sau khi có dataset đã xác nhận và một môi trường PyTorch dùng được GPU
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_finetune --name v1 --device 0 --train
```

Lệnh thứ hai chỉ kiểm tra cấu hình. Khi chạy bằng môi trường CUDA riêng, thay đường dẫn Python tương ứng. Lượt train có chủ đích mới tạo `data/results/plate_yolo/training/<name>/weights/best.pt` và provenance. Script kiểm tra manifest, SHA-256, nhãn và sự độc lập nhóm trước khi gọi trainer. Checkpoint `ai/models/license_plate.pt` dùng làm nguồn khởi tạo.

## Đánh giá

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_evaluate --raw-latency data/raw --device cpu --limit 32 --name old-vs-finetune
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_evaluate --dataset ai/datasets/license_plate/prepared/v1 --candidate data/results/plate_yolo/training/v1/weights/best.pt --device cpu --name test-comparison
```

Trên test đã khóa, hai checkpoint dùng cùng thiết bị, kích thước ảnh và ngưỡng hậu xử lý. Công cụ lấy mAP50, mAP50–95, Precision và Recall từ `model.val`. Độ trễ p50/p95 đo YOLO batch 1 sau warm-up, gồm tiền xử lý, suy luận và NMS, loại thời gian tải tệp và OCR. Chế độ `--raw-latency` tạo hàng số đo model cũ trên ảnh không nhãn và để trống các cột độ chính xác. Mục fine-tune đang chờ `best.pt`. [Định nghĩa chỉ số Ultralytics](https://docs.ultralytics.com/guides/yolo-performance-metrics)

Trong lượt đo 32 ảnh từ `data/raw`, model cũ đạt **28,5 ms p50** và **43,3 ms p95** trên CPU với bốn luồng và `imgsz=640`. Kiểm thử đã chạy qua Ultralytics validation thật trên dữ liệu tổng hợp riêng. Script chia tập từ chối 945 ảnh thật vì thiếu nhãn, và checkpoint đang chạy giữ nguyên SHA-256.

Các thư mục `ai/datasets/` và `data/results/` được Git bỏ qua. Báo cáo và ảnh rà soát lưu cục bộ.

## Thử nghiệm Kaggle v1

Nguồn của Nhi Huynh công bố giấy phép MIT. Tệp tải về có 8.259 cặp ảnh–nhãn và 8.452 khung hợp lệ theo cú pháp. Split của nguồn có một nhóm ảnh trùng byte qua nhiều tập và 76 nhóm tên gốc có biến thể nằm ở nhiều tập. Nhóm `CarLongPlateGen` và các biến thể đặt tên theo phép tăng cường được giữ ở kho nguồn. Thử nghiệm dưới đây dùng một bộ nhỏ được rà soát riêng. [Bộ nguồn Kaggle](https://www.kaggle.com/datasets/miahuynh04/vietnamese-license-plate-detection)

Tôi đã xem các ảnh overlay trước khi khóa 40 ảnh xe máy từ camera cho train, 11 ảnh xe máy từ nhóm ảnh chụp gần cho validation và 22 ảnh ô tô từ camera cổng dành riêng cho test. Kiểm tra hash và nhóm nguồn trên bộ đã chọn không phát hiện liên kết giữa các split. Chưa xác minh được camera này có từng xuất hiện trong dữ liệu huấn luyện checkpoint gốc hay không.

Dataset đã khóa nằm tại `ai/datasets/vietnam_plates/data.yaml`; bản snapshot thực nghiệm nằm trong `prepared/kaggle-pilot-v1`. Batch riêng từ `data/raw` giữ 1.215 ảnh đại diện sau khử 80 bản sao, có 858 khung đề xuất ở ngưỡng 0,75 và 360 ảnh chưa có khung. Mở `review/raw-cpu-v1/index.html` để sửa và xuất JSON. Chỉ các ảnh được xác nhận mới vào build. Test tự tạo từ dữ liệu cục bộ cần một batch `propose --manual` riêng trên ảnh thật từ các phiên độc lập.

```powershell
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_review propose --threshold 0.75 --name review-new
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_finetune --dataset ai/datasets/vietnam_plates --device cpu --cpu-threads 4 --imgsz 320 --name rerun-kaggle-pilot --train
.\.venv312\Scripts\python.exe -B -m ai.scripts.plate_evaluate --dataset ai/datasets/vietnam_plates --candidate data/results/plate_yolo/training/kaggle-pilot-320/weights/best.pt --device cpu --imgsz 640 --limit 0 --name rerun-kaggle-test
```

| Tập và kích thước | mAP50 cũ / mới | mAP50–95 cũ / mới | FP / FN cũ → mới |
|---|---:|---:|---:|
| Test camera ô tô, 640 px | 99,5% / 88,3% | 57,3% / 47,1% | 1 / 0 → 9 / 1 |
| Test camera ô tô, 320 px | 99,5% / 90,8% | 64,6% / 33,3% | 0 / 0 → 1 / 10 |
| Validation xe máy, 640 px | 33,7% / 1,3% | 16,3% / 0,9% | 2 / 9 → 3 / 11 |

FP/FN được tính với confidence 0,25 và IoU đối sánh 0,5. Hàng validation xe máy phục vụ chẩn đoán vì tập này được dùng để lựa chọn checkpoint. Lượt fine-tune năm epoch tạo `data/results/plate_yolo/training/kaggle-pilot-320/weights/best.pt`. Kết quả thấp hơn ở cả hai kích thước test, nên API tiếp tục dùng checkpoint cũ.

EasyOCR chạy trên 16 biển một dòng đã chép văn bản thủ công. YOLO baseline bắt trúng 16/16 khung chuẩn ở IoU 0,5. Tỷ lệ đọc đúng toàn bộ là 0/16 với tất cả cấu hình đã thử. CER baseline là 30,5%; beam search đạt 28,9%. Lỗi thường gặp nhất của baseline là đọc chữ số 5 thành 6. Chưa có phép đo OCR hai dòng hoặc so sánh PaddleOCR trên bộ này. Báo cáo OCR ở `data/results/alpr/kaggle-pilot-ocr/report.json`.
