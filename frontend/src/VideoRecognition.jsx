import { useRef, useState } from "react";
import { Clock3, Film, ScanLine } from "lucide-react";
import MediaUpload from "./components/MediaUpload";
import { Badge, EmptyState, Feedback, Loading, PageHeading, Panel } from "./components/ui";
import { displayPlate, formatConfidence, formatCount } from "./format";
import { useMediaRecognition } from "./useMediaRecognition";

const secondsFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });

function validateVideo(file) {
  if (!file.name.toLowerCase().endsWith(".mp4")) return "Chỉ hỗ trợ video MP4.";
  if (!file.size) return "Tệp video trống.";
  return file.size > 100 * 1024 * 1024 ? "Video không được vượt quá 100 MB." : "";
}

export default function VideoRecognition() {
  const videoRef = useRef(null);
  const [playback, setPlayback] = useState(null);
  const media = useMediaRecognition({
    path: "/api/video/recognize",
    validate: validateVideo,
    fallback: "Không thể nhận diện biển số từ video.",
  });
  const { result, loading, preview } = media;
  const events = result?.events ?? [];
  const canSeek = playback?.url === preview && playback.status === "ready";
  const previewError = playback?.url === preview && playback.status === "error";

  function seek(seconds) {
    const video = videoRef.current;
    if (!video || !canSeek) return;

    video.currentTime = Number(seconds);
    video.scrollIntoView({ block: "nearest" });
  }

  return (
    <main className="module-page">
      <PageHeading title="Nhận diện video" description="Xem biển số được phát hiện và đối chiếu tại thời điểm tương ứng trong video." />
      <div className="module-split">
        <MediaUpload media={media} title="Video đầu vào" accept=".mp4,video/mp4" help="MP4 · Tối đa 100 MB và 60 giây" selectLabel="Chọn video" busyLabel="Đang phân tích video">
          {preview && (
            <>
              <figure className="media-preview">
                <video
                  ref={videoRef}
                  src={preview}
                  controls
                  playsInline
                  preload="metadata"
                  aria-label="Video đã chọn"
                  onLoadedMetadata={() => setPlayback({ url: preview, status: "ready" })}
                  onError={() => setPlayback({ url: preview, status: "error" })}
                />
              </figure>
              {previewError && <Feedback tone="warning">Trình duyệt không phát được bản xem trước. Bạn vẫn có thể gửi video để nhận diện.</Feedback>}
            </>
          )}
        </MediaUpload>

        <Panel id="video-results" title="Kết quả phân tích" action={result && <Badge tone="blue">{formatCount(result.unique_plates)} biển số</Badge>}>
          <div aria-busy={loading}>
            {loading ? <Loading>Đang phân tích các khung hình đã lấy mẫu</Loading> : !result ? (
              <EmptyState icon={Film} title="Chưa có kết quả" description="Chọn video và bắt đầu nhận diện để xem các lượt phát hiện." />
            ) : (
              <div className="module-body">
                <div className="media-summary">
                  <Badge>{secondsFormat.format(result.duration_seconds)} giây</Badge>
                  <Badge>{formatCount(result.sampled_frames)} khung hình đã xử lý</Badge>
                </div>
                {result.failed_frames > 0 && (
                  <Feedback tone="warning">Không đọc được {formatCount(result.failed_frames)} khung hình đã chọn.</Feedback>
                )}
                {events.length === 0 ? (
                  <EmptyState icon={ScanLine} title="Không phát hiện biển số trong các khung hình đã lấy mẫu" />
                ) : (
                  <div className="media-result-list">
                    {events.map((event) => (
                      <article className="media-result" key={event.plate_number}>
                        <header>
                          <h3 className="ui-mono">{displayPlate(event.plate_number)}</h3>
                          <Badge tone={event.registered ? "green" : "neutral"}>{event.registered ? "Đã đăng ký" : "Chưa liên kết"}</Badge>
                        </header>
                        <div className="media-result-meta">
                          <span>Độ tin cậy YOLO <strong>{formatConfidence(event.confidence)}</strong></span>
                        </div>
                        <div className="module-actions">
                          <button className="ui-button" type="button" disabled={!canSeek} onClick={() => seek(event.timestamp_seconds)} aria-label={`Đến giây thứ ${secondsFormat.format(event.timestamp_seconds)}`}>
                            <Clock3 size={16} aria-hidden="true" />{secondsFormat.format(event.timestamp_seconds)} giây
                          </button>
                        </div>
                        {event.result_image && <figure className="media-preview"><img src={event.result_image} alt="Khung hình phát hiện biển số" loading="lazy" /></figure>}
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
