import { Image, ScanLine } from "lucide-react";
import { Badge, EmptyState, Loading, PageHeading, Panel } from "./components/ui";
import MediaUpload from "./components/MediaUpload";
import { displayPlate, formatConfidence, formatCount } from "./format";
import { useMediaRecognition } from "./useMediaRecognition";

function validateImage(file) {
  if (!["image/jpeg", "image/png"].includes(file.type)) return "Chỉ hỗ trợ ảnh JPG hoặc PNG.";
  if (!file.size) return "Tệp ảnh trống.";
  return file.size > 10 * 1024 * 1024 ? "Ảnh không được vượt quá 10 MB." : "";
}

export default function ImageRecognition() {
  const media = useMediaRecognition({
    path: "/api/recognize",
    validate: validateImage,
    fallback: "Không thể nhận diện biển số từ ảnh.",
  });
  const { result, loading, preview } = media;

  return (
    <main className="module-page">
      <PageHeading title="Nhận diện từ ảnh" description="Tải ảnh phương tiện để xác định vị trí và đọc nội dung biển số." />
      <div className="module-split">
        <MediaUpload media={media} title="Ảnh đầu vào" accept="image/jpeg,image/png" help="JPG hoặc PNG · Tối đa 10 MB" selectLabel="Chọn ảnh" busyLabel="Đang phân tích ảnh">
          {preview && <figure className="media-preview"><img src={preview} alt="Ảnh phương tiện đã chọn" /></figure>}
        </MediaUpload>

        <Panel id="image-results" title="Kết quả nhận diện" action={result && <Badge tone="blue">{formatCount(result.total_plates)} biển số</Badge>}>
          <div aria-busy={loading}>
            {loading ? <Loading>Đang phân tích ảnh bằng YOLO và EasyOCR</Loading> : !result ? (
              <EmptyState icon={Image} title="Chưa có kết quả" description="Kết quả sẽ xuất hiện sau khi ảnh được xử lý." />
            ) : (
              <div className="module-body">
                {result.result_image && (
                  <figure className="media-preview">
                    <figcaption>Ảnh sau YOLO</figcaption>
                    <img src={result.result_image} alt="Ảnh phương tiện với khung phát hiện biển số" />
                  </figure>
                )}
                {result.total_plates === 0 ? (
                  <EmptyState icon={ScanLine} title="Không phát hiện biển số" description="Thử ảnh rõ nét hơn và có đủ ánh sáng." />
                ) : (
                  <div className="media-result-list">
                    {result.plates.map((plate, index) => (
                      <article className="media-result" key={index}>
                        <header>
                          <h3 className="ui-mono">{displayPlate(plate.plate_number)}</h3>
                          <Badge tone={plate.registered ? "green" : "neutral"}>{plate.registered ? "Đã đăng ký" : "Chưa liên kết"}</Badge>
                        </header>
                        <div className="media-result-meta">
                          <span>Độ tin cậy YOLO <strong>{formatConfidence(plate.confidence)}</strong></span>
                          {plate.bounding_box && <span>Khung phát hiện <strong>{plate.bounding_box.join(", ")} px</strong></span>}
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </Panel>
      </div>
    </main>
  );
}
