import { useEffect, useState } from "react";
import "./History.css";

const API_BASE = "http://127.0.0.1:8000";

const emptyFilters = {
  search: "",
  start_date: "",
  end_date: "",
};

function History() {
  const [filters, setFilters] = useState(emptyFilters);
  const [applied, setApplied] = useState(emptyFilters);
  const [records, setRecords] = useState([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);

  // Tải dữ liệu từ MySQL thông qua FastAPI
  useEffect(() => {
    const controller = new AbortController();

    async function loadHistory() {
      setLoading(true);
      setError("");

      const params = new URLSearchParams({
        limit: "100",
      });

      if (applied.search.trim()) {
        params.set("search", applied.search.trim());
      }

      if (applied.start_date) {
        params.set("start_date", applied.start_date);
      }

      if (applied.end_date) {
        params.set("end_date", applied.end_date);
      }

      try {
        const response = await fetch(`${API_BASE}/api/history?${params}`, {
          signal: controller.signal,
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            typeof data.detail === "string"
              ? data.detail
              : "Không thể tải lịch sử",
          );
        }

        setRecords(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message);
          setRecords([]);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadHistory();

    return () => controller.abort();
  }, [applied, refresh]);

  // Tìm kiếm
  function handleSearch(event) {
    event.preventDefault();
    setApplied({ ...filters });
  }

  // Xóa bộ lọc
  function clearFilters() {
    setFilters({ ...emptyFilters });
    setApplied({ ...emptyFilters });
  }

  // Định dạng thời gian
  function formatDate(value) {
    if (!value) return "Chưa có";

    return value.replace("T", " ").slice(0, 19);
  }

  return (
    <main className="history-page">
      <section className="history-card">
        <h2>Lịch sử nhận diện biển số</h2>

        <p>Tra cứu các phương tiện đã được AI nhận diện và lưu vào MySQL.</p>

        {/* Form tìm kiếm */}
        <form className="history-filters" onSubmit={handleSearch}>
          <label className="history-field">
            Biển số xe
            <input
              type="text"
              placeholder="Ví dụ: 51A00530"
              value={filters.search}
              onChange={(e) =>
                setFilters({
                  ...filters,
                  search: e.target.value,
                })
              }
            />
          </label>

          <label className="history-field">
            Từ ngày
            <input
              type="date"
              value={filters.start_date}
              onChange={(e) =>
                setFilters({
                  ...filters,
                  start_date: e.target.value,
                })
              }
            />
          </label>

          <label className="history-field">
            Đến ngày
            <input
              type="date"
              value={filters.end_date}
              onChange={(e) =>
                setFilters({
                  ...filters,
                  end_date: e.target.value,
                })
              }
            />
          </label>

          <div className="history-actions">
            <button type="submit">Tìm kiếm</button>

            <button type="button" onClick={clearFilters}>
              Xóa lọc
            </button>

            <button type="button" onClick={() => setRefresh((n) => n + 1)}>
              Làm mới
            </button>
          </div>
        </form>
      </section>

      <section className="history-card">
        <h2>Danh sách phương tiện đã nhận diện</h2>

        <p>
          Đang hiển thị {records.length} bản ghi (tối đa 100 bản ghi gần nhất
          phù hợp bộ lọc).
        </p>

        {loading && <p>Đang tải lịch sử nhận diện...</p>}

        {error && <p className="history-error">{error}</p>}

        {!loading && !error && records.length === 0 && (
          <p>Chưa có dữ liệu phù hợp.</p>
        )}

        {!loading && records.length > 0 && (
          <div className="history-table-wrap">
            <table className="history-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Biển số</th>
                  <th>Độ tin cậy YOLO</th>
                  <th>Thời gian</th>
                  <th>Trạng thái</th>
                  <th>Hình ảnh</th>
                </tr>
              </thead>

              <tbody>
                {records.map((record) => (
                  <tr key={record.id}>
                    <td>{record.id}</td>

                    <td>
                      <strong>{record.plate_number}</strong>
                    </td>

                    <td>{(Number(record.confidence) * 100).toFixed(1)}%</td>

                    <td>{formatDate(record.recognized_at)}</td>

                    <td>
                      {record.direction === "IN"
                        ? "Xe vào"
                        : record.direction === "OUT"
                          ? "Xe ra"
                          : "Chưa xác định"}
                    </td>

                    <td>
                      {record.image_url ? (
                        <a
                          href={API_BASE + record.image_url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <img
                            className="history-thumb"
                            src={API_BASE + record.image_url}
                            alt="Ảnh phương tiện"
                            loading="lazy"
                          />
                        </a>
                      ) : (
                        "Không có ảnh"
                      )}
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

export default History;
