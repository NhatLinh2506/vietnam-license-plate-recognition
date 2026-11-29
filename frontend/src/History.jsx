import { useState } from "react";
import { History as HistoryIcon, RefreshCw, Search } from "lucide-react";
import { Badge, EmptyState, Feedback, Loading, PageHeading, Pagination, Panel } from "./components/ui";
import { displayPlate, formatConfidence, formatTimestamp } from "./format";
import ProtectedImage from "./ProtectedImage";
import { useApiResource, usePagination } from "./useApiResource";
import "./History.css";

const emptyFilters = { search: "", start_date: "", end_date: "" };

const directions = {
  IN: { label: "Xe vào", tone: "green" },
  OUT: { label: "Xe ra", tone: "blue" },
  UNKNOWN: { label: "Chưa xác nhận vào/ra", tone: "neutral" },
};

export default function History() {
  const [filters, setFilters] = useState(emptyFilters);
  const [applied, setApplied] = useState(emptyFilters);
  const [validation, setValidation] = useState("");
  const params = new URLSearchParams({ limit: "100" });

  for (const [name, value] of Object.entries(applied)) {
    if (value) params.set(name, value);
  }

  const records = useApiResource(`/api/history?${params}`, "Không thể tải lịch sử nhận diện.");
  const list = usePagination(records.data ?? []);

  function update(event) {
    const { name, value } = event.target;
    setFilters((current) => ({ ...current, [name]: value }));
    setValidation("");
  }

  function apply(event) {
    event.preventDefault();

    if (filters.start_date && filters.end_date && filters.start_date > filters.end_date) {
      setValidation("Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.");
      return;
    }

    setApplied({ ...filters, search: filters.search.trim() });
    list.onChange(1);
  }

  return (
    <main className="module-page">
      <PageHeading
        title="Lịch sử nhận diện"
        description="Tra cứu kết quả đã lưu và đối chiếu ảnh phương tiện."
        actions={<button className="ui-button" type="button" disabled={records.loading} onClick={records.refresh}><RefreshCw size={16} aria-hidden="true" /> Làm mới</button>}
      />

      <Panel id="recognition-history-title" title="Kết quả nhận diện" description="Hiển thị tối đa 100 kết quả mới nhất theo bộ lọc.">
        <form className="ui-filters" onSubmit={apply}>
          <label className="ui-field ui-search-field">
            Biển số xe
            <input type="search" name="search" value={filters.search} maxLength={30} placeholder="Nhập biển số để tra cứu" onChange={update} />
          </label>
          <label className="ui-field">
            Từ ngày
            <input type="date" name="start_date" value={filters.start_date} onChange={update} />
          </label>
          <label className="ui-field">
            Đến ngày
            <input type="date" name="end_date" value={filters.end_date} onChange={update} />
          </label>
          <div className="module-actions">
            <button className="ui-button ui-button-primary" type="submit"><Search size={16} aria-hidden="true" /> Tìm kiếm</button>
            {Object.values(filters).some(Boolean) || Object.values(applied).some(Boolean) ? (
              <button className="ui-button" type="button" onClick={() => {
                setFilters(emptyFilters);
                setApplied(emptyFilters);
                setValidation("");
                list.onChange(1);
              }}>Xóa bộ lọc</button>
            ) : null}
          </div>
        </form>

        {(validation || records.error) && <div className="module-body"><Feedback>{validation || records.error}</Feedback></div>}
        <div aria-busy={records.loading}>
          {records.loading && !records.data ? (
            <Loading>Đang tải lịch sử nhận diện</Loading>
          ) : !records.error && !list.total ? (
            <EmptyState icon={HistoryIcon} title="Chưa có kết quả phù hợp" />
          ) : list.total > 0 && (
            <>
              <div className="ui-table-wrap">
                <table className="ui-table ui-table-responsive">
                  <thead>
                    <tr><th scope="col">Ảnh phương tiện</th><th scope="col">Biển số</th><th scope="col">Độ tin cậy YOLO</th><th scope="col">Thời điểm</th><th scope="col">Trạng thái</th></tr>
                  </thead>
                  <tbody>
                    {list.rows.map((record) => {
                      const direction = directions[record.direction];
                      const label = displayPlate(record.plate_number);
                      const review = !record.plate_number || record.plate_number === "UNKNOWN" || (record.confidence != null && record.confidence < 0.5);

                      return (
                        <tr key={record.id}>
                          <td data-label="Ảnh phương tiện"><ProtectedImage key={record.image_url} path={record.image_url} label={label} /></td>
                          <td data-label="Biển số"><strong className="ui-mono">{label}</strong></td>
                          <td data-label="Độ tin cậy YOLO">{formatConfidence(record.confidence)}</td>
                          <td data-label="Thời điểm"><time dateTime={record.recognized_at ?? undefined}>{formatTimestamp(record.recognized_at)}</time></td>
                          <td data-label="Trạng thái">
                            <div className="history-status">
                              <Badge tone={review ? "amber" : "green"}>{review ? "Cần kiểm tra" : "Đã đọc biển số"}</Badge>
                              <Badge tone={direction?.tone}>{direction?.label ?? "Chưa rõ hướng"}</Badge>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <Pagination {...list} />
            </>
          )}
        </div>
      </Panel>
    </main>
  );
}
