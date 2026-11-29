# Huấn luyện, đánh giá và kiểm tra AI

Các lệnh chạy từ gốc repo với Python 3.12 đã kích hoạt. Repo bỏ qua dataset, cache, checkpoint và kết quả nên sau khi clone cần chuẩn bị chúng cục bộ. Xem [cài đặt YOLO và EasyOCR](../README.md#cai-dat) trước.

## 1. Chuẩn bị ảnh và nhãn

Thu thập ảnh được phép sử dụng. Ghi mã xe/phiên quay để chia theo nhóm. Nên có biển một dòng, hai dòng, xe máy và ô tô, góc nghiêng, biển nhỏ, thiếu sáng và ảnh âm tính đã xác nhận không thấy biển. Tách sẵn ảnh test thật từ các phiên độc lập; bộ kiểm tra OCR cần cả văn bản chuẩn đối chiếu thủ công.

YOLO Detection dùng một tệp TXT tương ứng với mỗi ảnh. Một dòng trên mỗi biển có dạng `class x_center y_center width height`. Giá trị tâm và chiều rộng/cao chuẩn hóa theo kích thước ảnh. Dự án dùng ID `0` cho `license_plate`. Ví dụ hình học, với tâm tại 50% ngang và 60% dọc:

```text
0 0.50 0.60 0.25 0.12
```

Review hình chữ nhật sát vùng biển. Một ảnh có hai biển cần hai dòng. Tệp nhãn rỗng chỉ có nghĩa ảnh âm tính sau khi đã xem. Ảnh chưa rà soát để ngoài snapshot.

## 2. Tạo batch duyệt và chia train/val/test

Tạo một thư mục test độc lập trong dữ liệu cục bộ và chuẩn bị bộ phát triển trong `data/raw`.

```powershell
New-Item -ItemType Directory -Path 'data/processed/independent-test' -Force
python -B -m ai.scripts.plate_dataset audit --source data/raw --name demo-audit
python -B -m ai.scripts.plate_review propose --source data/raw --name demo-dev
python -B -m ai.scripts.plate_review propose --source data/processed/independent-test --manual --name demo-test
```

- Lệnh đầu tạo nơi đặt ảnh thật độc lập. Sao chép bộ ảnh độc lập vào đó trước lệnh tạo batch test.
- `plate_dataset audit` kiểm kê ảnh, nhãn và trùng lặp. Báo cáo nằm dưới `data/results/plate_yolo/`.
- `propose` tạo batch phát triển; dùng nhãn nếu đã có hoặc gợi ý khung từ detector production. Có thể thêm `--manual` để tự vẽ toàn bộ.
- Batch test dùng `--manual`. Mã dự án chỉ cho chọn vai trò test với nguồn thật, phiên độc lập và batch thủ công.

Mở `ai/datasets/vietnam_plates/review/demo-dev/index.html` rồi trang tương ứng của `demo-test` trong trình duyệt. Duyệt ảnh/khung, sửa hoặc thêm khung, chọn nguồn và mã nhóm. Xác nhận quyền sử dụng. Ảnh phát triển dùng vai trò train/validation. Ảnh test chọn test và đánh dấu phiên thật độc lập. Xuất hai file JSON từ nút tải xuống.

```powershell
$devReview = Read-Host 'Đường dẫn JSON review đã tải của demo-dev'
$testReview = Read-Host 'Đường dẫn JSON review đã tải của demo-test'
python -B -m ai.scripts.plate_review build --batch-export demo-dev "$devReview" --batch-export demo-test "$testReview" --name v1 --seed 23
```

Hai biến trỏ tới đúng bản review. `build` kiểm tra hash, nhãn, nguồn và nhóm, giữ test cố định, chia phần phát triển thành train/val, rồi tạo snapshot tại `ai/datasets/vietnam_plates/prepared/v1`. Code lấy mẫu theo nhóm, nên tỷ lệ thực tế phụ thuộc số xe/phiên. Test, val và train đều cần ảnh có biển. Tên snapshot phải mới. Nếu một nhóm trùng hoặc gần trùng chạm nhiều tập, quay lại rà soát nhóm và nguồn.

Snapshot tạo `images/{train,val,test}`, `labels/{train,val,test}`, `manifest.json` và `data.yaml`. Script tự sinh YAML với đường dẫn **tuyệt đối của snapshot trên máy đang chuẩn bị**. Phần cấu trúc có dạng:

```yaml
path: C:/du-lieu/vi-du/ai/datasets/vietnam_plates/prepared/v1
train: images/train
val: images/val
test: images/test
names:
  0: license_plate
```

Giá trị `path` trên chỉ minh họa. Dùng file được sinh thực tế. Khi chuyển sang máy khác, tạo snapshot phù hợp với đường dẫn đích và kiểm tra lại manifest. Script train/evaluate kiểm tra hash, nhãn và tập trước khi sử dụng. Ground truth của test cần giữ ngoài quá trình chọn epoch, threshold hoặc cấu hình OCR.

## 3. Fine-tune và kiểm tra phần cứng

```powershell
python -B -m ai.scripts.plate_finetune --device-info
python -B -m ai.scripts.plate_finetune --dataset ai/datasets/vietnam_plates/prepared/v1 --device cpu --name check-v1
```

`--device-info` in phiên bản runtime, khả năng CUDA, GPU và VRAM khi có. Lệnh thứ hai chỉ xác thực dataset và in cấu hình. API inference dùng CPU; script train có thể chọn GPU nếu bản PyTorch đang dùng thực sự nhận CUDA.

Sau khi nhãn đã xác minh, có thể chạy thử CPU:

```powershell
python -B -m ai.scripts.plate_finetune --dataset ai/datasets/vietnam_plates/prepared/v1 --device cpu --cpu-threads 4 --name cpu-smoke-v1 --train
```

`--train` mới bắt đầu train từ `ai/models/license_plate.pt`. CPU mặc định trong `ai/config/plate_finetune.json` dùng 5 epoch, batch 2, imgsz 416, patience 3. CPU smoke phù hợp kiểm tra pipeline. Để train GPU từ môi trường đã nhận thiết bị, chọn `--device 0` bằng tên lượt mới. Cấu hình GPU mặc định 50 epoch, imgsz 640, patience 12, batch điều chỉnh theo VRAM. Muốn thử imgsz khác, dùng bội số dương của 32. GPU có thể hết VRAM khi tăng batch hoặc imgsz.

Lượt train tạo `data/results/plate_yolo/training/<name>/weights/best.pt` và `provenance.json` chứa cấu hình/hash. Tên mới giúp bảo toàn lượt trước. Production checkpoint vẫn ở đường dẫn riêng.

## 4. Đánh giá detector và OCR

```powershell
python -B -m ai.scripts.plate_evaluate --dataset ai/datasets/vietnam_plates/prepared/v1 --candidate data/results/plate_yolo/training/cpu-smoke-v1/weights/best.pt --device cpu --imgsz 640 --limit 0 --name compare-v1
```

Lệnh so production và candidate trên test đã khóa. `--limit 0` đo độ trễ trên tất cả ảnh, `--imgsz` đặt cùng kích thước cho cả hai. Báo cáo `comparison.csv` và `comparison.json` nằm trong `data/results/plate_yolo/compare-v1/`. Khi chỉ muốn xem thời gian nhưng chưa có nhãn, công cụ nhận `--raw-latency data/raw` thay cho `--dataset`; chế độ đó chỉ đo latency.

Precision là tỷ lệ phát hiện đúng trong dự đoán, Recall là tỷ lệ nhãn thật tìm được. mAP50 dùng IoU 0,50 và mAP50–95 dùng dải 0,50–0,95. Mức confidence ảnh hưởng TP/FP/FN, còn mAP được tổng hợp theo đường precision–recall. Xử lý nhanh không tự suy ra OCR đúng.

Để đánh giá OCR, cần JSON có tên ảnh tương đối và các khung pixel đã xác minh. Ví dụ schema nội dung:

```json
{
  "images": [
    {"image":"demo.jpg","plates":[{"box":[120,65,225,103],"text":"51A12345"}]},
    {"image":"demo-negative.jpg","plates":[]},
    {"image":"demo-unreviewed.jpg","plates":null}
  ]
}
```

`box` là `[x1,y1,x2,y2]` theo pixel, `text` là chuỗi đối chiếu bằng mắt hoặc `null` nếu chưa biết. Tên ảnh phải tương ứng file hiện có trong tập cục bộ. `plates: []` là ảnh âm tính đã xác minh, `plates: null` là chưa gán nhãn. Có thể tạo bản nháp bằng `--draft-labels` trong mode audit, rồi điền và lưu file JSON cục bộ theo kết quả review.

```powershell
$ocrLabels = Read-Host 'Đường dẫn JSON OCR đã xác minh'
python -B -m ai.scripts.plate_benchmark compare --images data/raw --labels "$ocrLabels" --limit 0 --threads 4 --name ocr-verified-v1
```

`compare` dùng service production làm baseline và thử profile ngoại tuyến. Kết quả ở `data/results/alpr/ocr-verified-v1/`. Exact Plate Accuracy so toàn chuỗi đã chuẩn hóa. CER là tổng thay/thêm/xóa ký tự chia số ký tự chuẩn. Ghi rõ số ảnh và tập test, ngưỡng IoU ghép, nhận diện bỏ sót và phạm vi thời gian đo. Khi chưa có nhãn bbox hoặc văn bản đã đối chiếu, kết quả chỉ dùng xem hành vi hoặc tốc độ.

## 5. Inference một ảnh và kiểm tra tích hợp

```powershell
$imageFile = Read-Host 'Đường dẫn ảnh được phép dùng để debug'
python -B -m ai.scripts.plate_benchmark debug --debug-image "$imageFile" --profile baseline --name sample-image-v1
```

`debug` chạy pipeline trên ảnh cục bộ. Xem ảnh crop, ảnh đánh dấu và JSON trong `data/results/alpr/sample-image-v1/debug/`. Đổi tên lượt khi chạy lại để tách kết quả. File ảnh và chuỗi OCR có thể chứa dữ liệu cá nhân nên giữ trong vùng dữ liệu đã ignore.

Để thử một candidate, đánh giá offline bằng `--candidate` trước. Kiểm tra class map `0: license_plate`, lưu SHA-256, so trên cùng tập độc lập và kiểm tra recall, false positive, ảnh một/hai dòng, CPU latency. Nếu phiên bản mới tốt hơn và được duyệt, sao lưu file model đang dùng và thử candidate với tên `license_plate.pt` trong **bản staging riêng**, sau đó khởi động lại backend và chạy lại regression AI/API. API nạp từ đường dẫn cố định `ai/models/license_plate.pt` và cache model theo tiến trình. Lưu bản sao/hashes trước khi đưa model mới vào môi trường hoạt động.

Đợt audit hiện tại giữ production vì fine-tune thấp hơn trên 22 ảnh ô tô test. mAP50–95 ở 640 là 57,32% production và 47,05% fine-tune. Các thống kê cục bộ chỉ áp dụng cho tập đã đo. Tập test giữ riêng với lượt fine-tune; chưa có xác nhận tập đó độc lập với dữ liệu pretrain của production. Webcam vật lý đã lấy được khung, còn Exact/CER trên biển webcam đã gán nhãn vẫn cần phép đo riêng.

[Quay lại README](../README.md).
