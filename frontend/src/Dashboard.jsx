import { useEffect, useState } from "react";
import "./Dashboard.css";
import { apiFetch } from "./api";
const API_URL = "http://127.0.0.1:8000/api/dashboard/stats";

function Dashboard() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);

  // ====================================
  // 1. LẤY DỮ LIỆU TỪ FASTAPI
  // ====================================

  useEffect(() => {
    const controller = new AbortController();

    async function loadDashboard() {
      setLoading(true);
      setError("");

      try {
        const response = await apiFetch("/api/dashboard/stats", {
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error(`Không thể tải Dashboard (HTTP ${response.status})`);
        }

        const data = await response.json();
        setStats(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message);
          setStats(null);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadDashboard();

    return () => controller.abort();
  }, [reload]);

  // ====================================
  // 2. ĐỊNH DẠNG DỮ LIỆU
  // ====================================

  function formatNumber(value) {
    return Number(value ?? 0).toLocaleString("vi-VN");
  }

  function formatDate(value) {
    if (!value) return "Chưa có";

    return value.replace("T", " ").slice(0, 19);
  }

  function shortDate(value) {
    if (!value) return "";

    const parts = value.split("-");
    return `${parts[2]}/${parts[1]}`;
  }

  // ====================================
  // 3. TRẠNG THÁI TẢI DỮ LIỆU
  // ====================================

  if (loading) {
    return (
      <main className="dashboard-page">
        <div className="dashboard-panel">Đang tải dữ liệu Dashboard...</div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="dashboard-page">
        <div className="dashboard-panel">
          <h2>Không thể tải Dashboard</h2>
          <p className="dashboard-error">{error}</p>

          <button
            className="dashboard-refresh"
            onClick={() => setReload((n) => n + 1)}
          >
            Thử lại
          </button>
        </div>
      </main>
    );
  }

  if (!stats) return null;

  // ====================================
  // 4. CHUẨN BỊ DỮ LIỆU BIỂU ĐỒ
  // ====================================

  const days = stats.by_day ?? [];

  const maxCount = Math.max(1, ...days.map((item) => item.count));

  const recent = stats.recent ?? [];

  // ====================================
  // 5. GIAO DIỆN DASHBOARD
  // ====================================

  return (
    <main className="dashboard-page">
      <div className="dashboard-heading">
        <div>
          <h2>Dashboard tổng quan</h2>
          <p>Theo dõi hoạt động nhận diện biển số xe.</p>
        </div>

        <button
          className="dashboard-refresh"
          onClick={() => setReload((n) => n + 1)}
        >
          ↻ Làm mới dữ liệu
        </button>
      </div>

      {/* 4 THẺ THỐNG KÊ */}

      <div className="dashboard-stats">
        <div className="dashboard-stat-card">
          <span>🚗 Phương tiện đăng ký</span>
          <strong>{formatNumber(stats.total_vehicles)}</strong>
          <small>Tổng số xe trong hệ thống</small>
        </div>

        <div className="dashboard-stat-card">
          <span>📷 Tổng lượt nhận diện</span>
          <strong>{formatNumber(stats.total_recognitions)}</strong>
          <small>Tổng số bản ghi AI</small>
        </div>

        <div className="dashboard-stat-card">
          <span>📅 Nhận diện hôm nay</span>
          <strong>{formatNumber(stats.today_recognitions)}</strong>
          <small>Theo ngày của Backend</small>
        </div>

        <div className="dashboard-stat-card">
          <span>⚠️ Kết quả cần kiểm tra</span>
          <strong>{formatNumber(stats.review_needed)}</strong>
          <small>YOLO dưới 50% hoặc OCR không đọc được</small>
        </div>
      </div>

      {/* BIỂU ĐỒ 7 NGÀY */}

      <section className="dashboard-panel">
        <h3>Thống kê nhận diện 7 ngày gần nhất</h3>

        <p className="dashboard-subtitle">
          Số bản ghi nhận diện được lưu mỗi ngày.
        </p>

        {days.every((item) => item.count === 0) && (
          <p>Chưa có dữ liệu trong 7 ngày gần nhất.</p>
        )}

        <div className="dashboard-chart-scroll">
          <div className="dashboard-chart">
            {days.map((item) => {
              const height =
                item.count === 0
                  ? 0
                  : Math.max(7, (item.count / maxCount) * 100);

              return (
                <div className="dashboard-bar-item" key={item.date}>
                  <span className="dashboard-bar-count">{item.count}</span>

                  <div className="dashboard-bar-track">
                    <div
                      className="dashboard-bar"
                      style={{ height: `${height}%` }}
                      title={`${item.date}: ${item.count} lượt`}
                    />
                  </div>

                  <span className="dashboard-bar-date">
                    {shortDate(item.date)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* NHẬN DIỆN GẦN ĐÂY */}

      <section className="dashboard-panel">
        <h3>5 lần nhận diện gần nhất</h3>

        {recent.length === 0 ? (
          <p>Chưa có lịch sử nhận diện.</p>
        ) : (
          <div className="dashboard-table-wrap">
            <table className="dashboard-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Biển số</th>
                  <th>Độ tin cậy YOLO</th>
                  <th>Thời gian</th>
                  <th>Liên kết phương tiện</th>
                </tr>
              </thead>

              <tbody>
                {recent.map((item) => (
                  <tr key={item.id}>
                    <td>{item.id}</td>

                    <td>
                      <strong>{item.plate_number}</strong>
                    </td>

                    <td>{(Number(item.confidence) * 100).toFixed(1)}%</td>

                    <td>{formatDate(item.recognized_at)}</td>

                    <td>
                      {item.linked_vehicle ? "Đã liên kết" : "Chưa liên kết"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

export default Dashboard;
