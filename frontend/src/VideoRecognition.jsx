import { useEffect, useState } from "react";
import { apiFetch } from "./api";
import "./VideoRecognition.css";

function VideoRecognition() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Giải phóng đường dẫn video khi thay đổi
  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  // =====================================
  // 1. CHỌN VIDEO
  // =====================================

  function handleFileChange(event) {
    const selectedFile = event.target.files?.[0];

    if (!selectedFile) return;

    setError("");
    setResult(null);
    setFile(null);
    setPreview("");

    if (!selectedFile.name.toLowerCase().endsWith(".mp4")) {
      setError("Chỉ hỗ trợ video MP4");
      return;
    }

    if (selectedFile.size > 100 * 1024 * 1024) {
      setError("Video không được vượt quá 100 MB");
      return;
    }

    setFile(selectedFile);
    setPreview(URL.createObjectURL(selectedFile));
  }

  // =====================================
  // 2. GỬI VIDEO ĐẾN FASTAPI
  // =====================================

  async function handleRecognize() {
    if (!file) {
      setError("Vui lòng chọn video");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();

      formData.append("file", file);

      const response = await apiFetch("/api/video/recognize", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string"
            ? data.detail
            : "Không thể xử lý video",
        );
      }

      setResult(data);
    } catch (err) {
      setError(err.message || "Không thể kết nối Backend");
    } finally {
      setLoading(false);
    }
  }

  // =====================================
  // 3. GIAO DIỆN
  // =====================================

  return (
    <main className="video-page">
      <section className="video-card">
        <h2>Nhận diện biển số từ Video</h2>

        <p>Tải video phương tiện để AI phát hiện và nhận dạng biển số xe.</p>

        <label className="video-upload">
          <span>🎬 Chọn video MP4</span>

          <input
            type="file"
            accept=".mp4,video/mp4"
            onChange={handleFileChange}
            disabled={loading}
          />
        </label>

        <p className="video-note">Giới hạn: 100 MB, tối đa 60 giây.</p>

        {preview && (
          <div className="video-preview">
            <h3>Video đầu vào</h3>

            <video src={preview} controls width="100%" />
          </div>
        )}

        <button
          className="video-recognize-btn"
          onClick={handleRecognize}
          disabled={!file || loading}
        >
          {loading ? "AI đang xử lý video..." : "Bắt đầu nhận diện"}
        </button>

        {loading && (
          <p className="video-note">
            Đang phân tích các khung hình bằng YOLO và EasyOCR trên CPU.
          </p>
        )}

        {error && <p className="video-error">{error}</p>}
      </section>

      {result && (
        <section className="video-card">
          <h2>Kết quả phân tích Video</h2>

          <div className="video-stats">
            <div>
              <span>Thời lượng</span>
              <strong>{Number(result.duration_seconds).toFixed(1)}s</strong>
            </div>

            <div>
              <span>Khung hình đã xử lý</span>
              <strong>{result.sampled_frames}</strong>
            </div>

            <div>
              <span>Biển số duy nhất</span>
              <strong>{result.unique_plates}</strong>
            </div>
          </div>

          {result.events.length === 0 && (
            <p>Không phát hiện được biển số trong các khung hình đã lấy mẫu.</p>
          )}

          {result.events.map((event, index) => (
            <div className="video-result" key={index}>
              <h3>Phương tiện {index + 1}</h3>

              <div className="video-plate">{event.plate_number}</div>

              <p>
                Thời điểm phát hiện:{" "}
                <strong>
                  {Number(event.timestamp_seconds).toFixed(1)} giây
                </strong>
              </p>

              <p>
                Độ tin cậy YOLO:{" "}
                <strong>{(Number(event.confidence) * 100).toFixed(1)}%</strong>
              </p>

              <p>
                Trạng thái:{" "}
                <strong>
                  {event.registered
                    ? "Đã đăng ký"
                    : "Chưa đăng ký hoặc cần kiểm tra"}
                </strong>
              </p>

              {event.result_image && (
                <img
                  src={event.result_image}
                  alt={`Khung hình nhận diện ${index + 1}`}
                  className="video-result-image"
                />
              )}
            </div>
          ))}
        </section>
      )}
    </main>
  );
}

export default VideoRecognition;
