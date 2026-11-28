import { useEffect, useState } from "react";
import History from "./History";
import Vehicles from "./Vehicles";
import "./App.css";
import Dashboard from "./Dashboard";
import Login from "./Login";
import VideoRecognition from "./VideoRecognition";
import { apiFetch, getToken, getRole, saveAuth, clearAuth } from "./api";
import Parking from "./Parking";
import CameraRecognition from "./CameraRecognition";
const API_URL = "http://127.0.0.1:8000/api/recognize";

function App() {
  const [page, setPage] = useState("dashboard");

  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [token, setToken] = useState(() => getToken());
  const [role, setRole] = useState(() => getRole());

  useEffect(() => {
    function handleExpired() {
      setToken(null);
      setRole(null);
    }

    window.addEventListener("auth-expired", handleExpired);

    return () => {
      window.removeEventListener("auth-expired", handleExpired);
    };
  }, []);

  function handleLoginSuccess(data) {
    saveAuth(data);

    setToken(data.access_token);
    setRole(data.role);

    setPage("dashboard");
  }

  function handleLogout() {
    clearAuth();

    setToken(null);
    setRole(null);
  }

  useEffect(() => {
    return () => {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
    };
  }, [preview]);

  // Chọn ảnh
  function handleFileChange(event) {
    const selectedFile = event.target.files?.[0];

    if (!selectedFile) return;

    if (!["image/jpeg", "image/png"].includes(selectedFile.type)) {
      setFile(null);
      setPreview("");
      setResult(null);
      setError("Chỉ hỗ trợ ảnh JPG hoặc PNG");
      return;
    }

    if (selectedFile.size > 10 * 1024 * 1024) {
      setFile(null);
      setPreview("");
      setResult(null);
      setError("Ảnh không được vượt quá 10MB");
      return;
    }

    setFile(selectedFile);
    setPreview(URL.createObjectURL(selectedFile));
    setResult(null);
    setError("");
  }

  // Gửi ảnh đến Backend
  async function handleRecognize() {
    if (!file) {
      setError("Vui lòng chọn ảnh trước");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await apiFetch("/api/recognize", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Nhận diện thất bại",
        );
      }

      setResult(data);
    } catch (err) {
      setError(err.message || "Không thể kết nối Backend");
    } finally {
      setLoading(false);
    }
  }
  if (!token) {
    return <Login onLogin={handleLoginSuccess} />;
  }
  return (
    <div className="app">
      <header className="header">
        <h1>Hệ thống nhận diện biển số xe AI</h1>
        <p>YOLO + EasyOCR + FastAPI + React + MySQL</p>
        <button type="button" onClick={handleLogout} className="logout-btn">
          Đăng xuất ({role === "admin" ? "Admin" : "Nhân viên"})
        </button>
      </header>
      <nav className="nav-tabs">
        <button
          className={page === "camera" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("camera")}
        >
          Camera trực tiếp
        </button>
        <button
          className={page === "parking" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("parking")}
        >
          Quản lý bãi xe
        </button>
        <button
          className={page === "video" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("video")}
        >
          Nhận diện Video
        </button>
        <button
          className={page === "dashboard" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("dashboard")}
        >
          Dashboard
        </button>
        <button
          className={page === "recognize" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("recognize")}
        >
          Nhận diện biển số
        </button>

        <button
          className={page === "history" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("history")}
        >
          Lịch sử nhận diện
        </button>
        <button
          className={page === "vehicles" ? "nav-tab active" : "nav-tab"}
          onClick={() => setPage("vehicles")}
        >
          Quản lý phương tiện
        </button>
      </nav>
      {page === "dashboard" ? (
        <Dashboard />
      ) : page === "camera" ? (
        <CameraRecognition />
      ) : page === "parking" ? (
        <Parking />
      ) : page === "video" ? (
        <VideoRecognition />
      ) : page === "history" ? (
        <History />
      ) : page === "vehicles" ? (
        <Vehicles isAdmin={role === "admin"} />
      ) : (
        <main className="container">
          <section className="card">
            <h2>Nhận diện biển số xe</h2>
            <p>Tải hình ảnh phương tiện để AI phân tích.</p>

            <label className="upload-box">
              <span>📷 Chọn hình ảnh phương tiện</span>
              <input
                type="file"
                accept="image/jpeg,image/png"
                onChange={handleFileChange}
              />
            </label>

            {preview && (
              <div className="image-section">
                <h3>Ảnh đầu vào</h3>
                <img src={preview} alt="Ảnh phương tiện" />
              </div>
            )}

            <button
              className="recognize-btn"
              onClick={handleRecognize}
              disabled={loading || !file}
            >
              {loading ? "Đang nhận diện..." : "Nhận diện biển số"}
            </button>

            {error && <p className="error">{error}</p>}
          </section>

          {result && (
            <section className="card">
              <h2>Kết quả nhận diện</h2>

              <p>
                Số biển số phát hiện: <strong>{result.total_plates}</strong>
              </p>

              {result.total_plates === 0 && (
                <p>Không phát hiện được biển số.</p>
              )}

              {result.plates.map((plate, index) => (
                <div className="plate-card" key={index}>
                  <h3>Biển số {index + 1}</h3>

                  <div className="plate-number">
                    {plate.plate_number || "Chưa đọc được"}
                  </div>

                  <p>Độ tin cậy YOLO: {(plate.confidence * 100).toFixed(1)}%</p>
                  <p>
                    Trạng thái:{" "}
                    <strong>
                      {plate.registered
                        ? "Đã đăng ký"
                        : "Chưa đăng ký hoặc cần kiểm tra"}
                    </strong>
                  </p>
                </div>
              ))}

              {result.result_image && (
                <div className="image-section">
                  <h3>Ảnh sau nhận diện</h3>

                  <img src={result.result_image} alt="Kết quả nhận diện" />
                </div>
              )}
            </section>
          )}
        </main>
      )}
    </div>
  );
}

export default App;
