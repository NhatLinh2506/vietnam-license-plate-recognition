import { useState } from "react";
import { ArrowDownLeft, ArrowUpRight, History, RefreshCw, SquareParking } from "lucide-react";
import { apiFetch, errorMessage, readJson } from "./api";
import { Badge, Dialog, EmptyState, Feedback, IconTile, Loading, PageHeading, Pagination, Panel } from "./components/ui";
import { formatCount, formatTimestamp } from "./format";
import { useApiResource, usePagination } from "./useApiResource";
import "./Parking.css";

const metrics = [
  { key: "vehicles_inside", name: "Xe đang trong bãi", icon: SquareParking, tone: "blue" },
  { key: "total_sessions", name: "Tổng lượt vào", icon: ArrowDownLeft, tone: "green" },
  { key: "completed_sessions", name: "Tổng lượt ra", icon: ArrowUpRight, tone: "violet" },
];

export default function Parking() {
  const [plate, setPlate] = useState("");
  const [filter, setFilter] = useState("");
  const [checkout, setCheckout] = useState(null);
  const [processing, setProcessing] = useState("");
  const [message, setMessage] = useState("");
  const [actionError, setActionError] = useState("");

  const summary = useApiResource("/api/parking/summary", "Không thể tải thống kê bãi xe.");
  const sessions = useApiResource("/api/parking/sessions", "Không thể tải lịch sử gửi xe.");
  const list = usePagination((sessions.data ?? []).filter((session) => !filter || session.status === filter));

  function refresh() {
    summary.refresh();
    sessions.refresh();
  }

  async function performAction(action, value) {
    if (processing) return;
    const plateNumber = value.trim();
    setMessage("");
    setActionError("");

    if (!plateNumber) {
      setActionError("Vui lòng nhập biển số xe.");
      return;
    }

    setProcessing(action);

    try {
      const response = await apiFetch(`/api/parking/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plate_number: plateNumber }),
      });
      const data = await readJson(response, "Không thể ghi nhận phương tiện.");

      const registeredPlate = data.session?.plate_number ?? plateNumber;
      setMessage(`Đã ghi nhận xe ${registeredPlate} ${action === "check-in" ? "vào bãi" : "ra bãi"}.`);
      setPlate("");
      setCheckout(null);
      refresh();
    } catch (error) {
      setActionError(errorMessage(error, "Không thể ghi nhận phương tiện."));
    } finally {
      setProcessing("");
    }
  }

  function dismissCheckout() {
    setCheckout(null);
    setActionError("");
  }

  return (
    <main className="module-page">
      <PageHeading
        title="Quản lý bãi xe"
        description="Ghi nhận xe vào, xe ra và theo dõi các lượt gửi xe."
        actions={<button className="ui-button" type="button" onClick={refresh} disabled={summary.loading || sessions.loading}><RefreshCw size={16} aria-hidden="true" /> Làm mới</button>}
      />

      <section className="parking-metrics" aria-label="Thống kê gửi xe" aria-busy={summary.loading}>
        {metrics.map(({ key, name, icon, tone }) => (
          <article className="ui-panel parking-metric" key={key}>
            <IconTile icon={icon} tone={tone} />
            <div><h2>{name}</h2><strong>{formatCount(summary.data?.[key])}</strong></div>
          </article>
        ))}
      </section>
      <Feedback tone="warning">{summary.error}</Feedback>
      <Feedback tone="success">{message}</Feedback>

      <Panel id="parking-record-title" title="Ghi nhận phương tiện">
        <form className="module-body" onSubmit={(event) => {
          event.preventDefault();
          performAction(event.nativeEvent.submitter?.value || "check-in", plate);
        }} aria-busy={!!processing && !checkout}>
          <div className="parking-form-row">
            <label className="ui-field">
              Biển số xe
              <input value={plate} onChange={(event) => {
                setPlate(event.target.value);
                setActionError("");
              }} placeholder="Nhập biển số cần ghi nhận" autoCapitalize="characters" maxLength={30} required disabled={!!processing} />
            </label>
            <div className="module-actions">
              <button className="ui-button ui-button-primary" type="submit" value="check-in" disabled={!!processing}>
                <ArrowDownLeft size={17} aria-hidden="true" />{processing === "check-in" ? "Đang ghi nhận" : "Ghi nhận xe vào"}
              </button>
              <button className="ui-button" type="submit" value="check-out" disabled={!!processing}>
                <ArrowUpRight size={17} aria-hidden="true" />{processing === "check-out" && !checkout ? "Đang ghi nhận" : "Ghi nhận xe ra"}
              </button>
            </div>
          </div>
          {!checkout && <Feedback>{actionError}</Feedback>}
        </form>
      </Panel>

      <Panel id="parking-sessions-title" title="Lịch sử xe vào / ra" description="Hiển thị tối đa 100 lượt gửi xe mới nhất.">
        <div className="ui-filters">
          <div className="ui-field">
            <label htmlFor="parking-status-filter">Trạng thái</label>
            <select id="parking-status-filter" value={filter} onChange={(event) => {
              setFilter(event.target.value);
              list.onChange(1);
            }}>
              <option value="">Tất cả trạng thái</option>
              <option value="IN">Trong bãi</option>
              <option value="OUT">Đã ra</option>
            </select>
          </div>
        </div>
        {sessions.error && <div className="module-body"><Feedback>{sessions.error}</Feedback></div>}
        <div aria-busy={sessions.loading}>
          {sessions.loading && !sessions.data ? (
            <Loading>Đang tải lượt gửi xe</Loading>
          ) : !sessions.error && !list.total ? (
            <EmptyState icon={History} title="Chưa có lượt gửi xe phù hợp" />
          ) : list.total > 0 && (
            <>
              <div className="ui-table-wrap">
                <table className="ui-table ui-table-responsive">
                  <thead>
                    <tr><th scope="col">Biển số</th><th scope="col">Đăng ký lúc vào</th><th scope="col">Giờ vào</th><th scope="col">Giờ ra</th><th scope="col">Trạng thái</th><th scope="col">Thao tác</th></tr>
                  </thead>
                  <tbody>
                    {list.rows.map((session) => (
                      <tr key={session.id}>
                        <td data-label="Biển số"><strong className="ui-mono">{session.plate_number}</strong></td>
                        <td data-label="Đăng ký lúc vào"><Badge tone={session.registered ? "blue" : "neutral"}>{session.registered ? "Đã đăng ký" : "Chưa đăng ký"}</Badge></td>
                        <td data-label="Giờ vào"><time dateTime={session.check_in_at ?? undefined}>{formatTimestamp(session.check_in_at)}</time></td>
                        <td data-label="Giờ ra"><time dateTime={session.check_out_at ?? undefined}>{formatTimestamp(session.check_out_at)}</time></td>
                        <td data-label="Trạng thái"><Badge tone={session.status === "IN" ? "green" : "neutral"}>{session.status === "IN" ? "Trong bãi" : "Đã ra"}</Badge></td>
                        <td data-label="Thao tác">
                          {session.status === "IN" ? (
                            <button className="ui-button" type="button" disabled={!!processing} onClick={() => {
                              setActionError("");
                              setCheckout(session);
                            }}>Cho xe ra</button>
                          ) : <span>—</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination {...list} />
            </>
          )}
        </div>
      </Panel>

      {checkout && (
        <Dialog title="Xác nhận xe ra bãi" onDismiss={dismissCheckout} busy={!!processing}>
          <p>Ghi nhận xe <strong className="ui-mono">{checkout.plate_number}</strong> ra bãi?</p>
          <Feedback>{actionError}</Feedback>
          <div className="module-actions">
            <button className="ui-button" type="button" onClick={dismissCheckout} disabled={!!processing}>Hủy</button>
            <button className="ui-button ui-button-primary" type="button" disabled={!!processing} onClick={() => performAction("check-out", checkout.plate_number)}>
              {processing ? "Đang ghi nhận" : "Xác nhận xe ra"}
            </button>
          </div>
        </Dialog>
      )}
    </main>
  );
}
