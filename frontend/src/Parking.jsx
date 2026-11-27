import { useEffect, useState } from "react";
import { apiFetch } from "./api";
import "./Parking.css";

function Parking() {
  const [plate, setPlate] = useState("");
  const [sessions, setSessions] = useState([]);
  const [summary, setSummary] = useState(null);

  const [reload, setReload] = useState(0);
  const [loading, setLoading] = useState(false);
  const [processing, setProcessing] = useState(false);

  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // ==================================
  // 1. TẢI DỮ LIỆU TỪ MYSQL
  // ==================================

  useEffect(() => {
    const controller = new AbortController();

    async function loadData() {
      setLoading(true);

      try {
        const [summaryResponse, listResponse] = await Promise.all([
          apiFetch("/api/parking/summary", {
            signal: controller.signal,
          }),
          apiFetch("/api/parking/sessions", {
            signal: controller.signal,
          }),
        ]);

        if (!summaryResponse.ok || !listResponse.ok) {
          throw new Error("Không thể tải dữ liệu bãi xe");
        }

        const summaryData = await summaryResponse.json();

        const listData = await listResponse.json();

        if (!controller.signal.aborted) {
          setSummary(summaryData);
          setSessions(listData);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadData();

    return () => controller.abort();
  }, [reload]);

  // ==================================
  // 2. CHECK-IN HOẶC CHECK-OUT
  // ==================================

  async function performAction(action, plateNumber) {
    if (processing) return;

    if (!plateNumber.trim()) {
      setError("Vui lòng nhập biển số xe");
      return;
    }

    setProcessing(true);
    setError("");
    setMessage("");

    try {
      const response = await apiFetch(`/api/parking/${action}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          plate_number: plateNumber,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        const detail = Array.isArray(data.detail)
          ? data.detail.map((e) => e.msg).join("; ")
          : data.detail;

        throw new Error(detail || "Thao tác thất bại");
      }

      setMessage(data.message);
      setPlate("");
      setReload((n) => n + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setProcessing(false);
    }
  }

  function formatTime(value) {
    return value ? value.replace("T", " ").slice(0, 19) : "—";
  }

  // ==================================
  // 3. GIAO DIỆN
  // ==================================

  return (
    <main className="parking-page">
      <section className="parking-panel">
        <div className="parking-heading">
          <div>
            <h2>Quản lý xe vào / ra</h2>
            <p>Kiểm soát phương tiện trong bãi xe.</p>
          </div>

          <button
            className="parking-btn neutral"
            onClick={() => setReload((n) => n + 1)}
          >
            Làm mới
          </button>
        </div>

        <div className="parking-stats">
          <div>
            <span>Xe đang trong bãi</span>
            <strong>{summary?.vehicles_inside ?? 0}</strong>
          </div>

          <div>
            <span>Tổng lượt gửi xe</span>
            <strong>{summary?.total_sessions ?? 0}</strong>
          </div>

          <div>
            <span>Lượt đã hoàn tất</span>
            <strong>{summary?.completed_sessions ?? 0}</strong>
          </div>
        </div>
      </section>

      <section className="parking-panel">
        <h2>Ghi nhận phương tiện</h2>

        <label className="parking-label">
          Biển số xe
          <input
            value={plate}
            onChange={(event) => setPlate(event.target.value)}
            placeholder="Ví dụ: 51A-005.30"
            maxLength={30}
          />
        </label>

        <div className="parking-actions">
          <button
            className="parking-btn checkin"
            disabled={processing}
            onClick={() => performAction("check-in", plate)}
          >
            Xe vào (Check-in)
          </button>

          <button
            className="parking-btn checkout"
            disabled={processing}
            onClick={() => performAction("check-out", plate)}
          >
            Xe ra (Check-out)
          </button>
        </div>

        {message && <p className="parking-success">{message}</p>}

        {error && <p className="parking-error">{error}</p>}
      </section>

      <section className="parking-panel">
        <h2>Lịch sử xe vào / ra</h2>
        <p>Hiển thị tối đa 100 lượt gần nhất.</p>

        {loading && <p>Đang tải dữ liệu...</p>}

        <div className="parking-table-wrapper">
          <table className="parking-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Biển số</th>
                <th>Đăng ký lúc vào</th>
                <th>Giờ vào</th>
                <th>Giờ ra</th>
                <th>Trạng thái</th>
                <th>Thao tác</th>
              </tr>
            </thead>

            <tbody>
              {sessions.map((s) => (
                <tr key={s.id}>
                  <td>{s.id}</td>

                  <td>
                    <strong>{s.plate_number}</strong>
                  </td>

                  <td>{s.registered ? "Đã đăng ký" : "Chưa đăng ký"}</td>

                  <td>{formatTime(s.check_in_at)}</td>
                  <td>{formatTime(s.check_out_at)}</td>

                  <td>
                    <span
                      className={
                        s.status === "IN"
                          ? "parking-status inside"
                          : "parking-status outside"
                      }
                    >
                      {s.status === "IN" ? "Trong bãi" : "Đã ra"}
                    </span>
                  </td>

                  <td>
                    {s.status === "IN" && (
                      <button
                        className="parking-btn checkout"
                        disabled={processing}
                        onClick={() => {
                          if (
                            window.confirm(`Cho xe ${s.plate_number} ra bãi?`)
                          ) {
                            performAction("check-out", s.plate_number);
                          }
                        }}
                      >
                        Cho xe ra
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {!loading && sessions.length === 0 && <p>Chưa có lượt gửi xe nào.</p>}
      </section>
    </main>
  );
}

export default Parking;
