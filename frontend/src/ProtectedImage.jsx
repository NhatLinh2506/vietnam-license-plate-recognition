import { useEffect, useState } from "react";
import { apiFetch } from "./api";

function ProtectedImage({ path }) {
  const [imageUrl, setImageUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Giải phóng URL ảnh khi không còn sử dụng
  useEffect(() => {
    return () => {
      if (imageUrl) {
        URL.revokeObjectURL(imageUrl);
      }
    };
  }, [imageUrl]);

  useEffect(() => {
    setImageUrl("");
    setError("");
  }, [path]);

  async function handleLoad() {
    if (!path || loading) return;

    setLoading(true);
    setError("");

    try {
      const response = await apiFetch(path);

      if (!response.ok) {
        throw new Error("Không thể tải ảnh phương tiện");
      }

      const blob = await response.blob();

      const url = URL.createObjectURL(blob);
      setImageUrl(url);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  if (!path) {
    return <span>Không có ảnh</span>;
  }

  if (imageUrl) {
    return (
      <a href={imageUrl} target="_blank" rel="noreferrer">
        <img src={imageUrl} alt="Ảnh phương tiện" className="history-thumb" />
      </a>
    );
  }

  return (
    <div>
      <button type="button" onClick={handleLoad} disabled={loading}>
        {loading ? "Đang tải..." : "Xem ảnh"}
      </button>

      {error && <small style={{ color: "red" }}>{error}</small>}
    </div>
  );
}

export default ProtectedImage;
