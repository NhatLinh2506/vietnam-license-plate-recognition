import { useEffect, useState } from "react";
import {
  ArrowRight, ArrowUpRight, BarChart3, CalendarDays, CarFront, CircleAlert,
  Film, History, Image, RefreshCw, ScanLine, SquareParking, Video,
} from "lucide-react";
import { apiFetch } from "./api";
import { Badge, EmptyState, IconTile, PageHeading, Panel } from "./components/ui";
import "./Dashboard.css";

const numberFormat = new Intl.NumberFormat("vi-VN");
const compactFormat = new Intl.NumberFormat("vi-VN", { notation: "compact" });
const dateFormat = new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "full",
  timeZone: "Asia/Ho_Chi_Minh",
});

const endpoints = {
  recognition: "/api/dashboard/stats",
  parking: "/api/parking/summary",
};

const initialReports = {
  recognition: { data: null, status: "loading" },
  parking: { data: null, status: "loading" },
};

const quickActions = [
  { id: "parking", icon: SquareParking, label: "Ghi nhận xe vào / ra", tone: "green" },
  { id: "recognize", icon: Image, label: "Nhận diện từ ảnh", tone: "violet" },
  { id: "video", icon: Film, label: "Phân tích video", tone: "violet" },
  { id: "vehicles", icon: CarFront, label: "Tra cứu phương tiện", tone: "blue" },
];

function formatCount(value) {
  return value == null ? "—" : numberFormat.format(value);
}

function formatDate(value, includeYear = false) {
  if (!value) return "—";
  const [year, month, day] = value.split("-");
  return includeYear ? `${day}/${month}/${year}` : `${day}/${month}`;
}

function MetricCard({ label, value, note, icon, tone, loading }) {
  return (
    <article className="dashboard-metric ui-panel" aria-busy={loading}>
      <div className="dashboard-metric-heading">
        <IconTile icon={icon} tone={tone} />
        <h2>{label}</h2>
      </div>
      {loading && value == null ? (
        <span className="dashboard-skeleton dashboard-metric-skeleton" aria-label="Đang tải" />
      ) : (
        <strong>{formatCount(value)}</strong>
      )}
      <p>{note}</p>
    </article>
  );
}

function RecognitionChart({ report }) {
  const days = report.data?.by_day ?? [];
  const hasActivity = days.some(({ count }) => count > 0);
  const max = Math.ceil(Math.max(1, ...days.map(({ count }) => count)) / 4) * 4;
  const ticks = [max, max * 0.75, max * 0.5, max * 0.25, 0];
  const range = days.length
    ? `${formatDate(days[0].date)} – ${formatDate(days.at(-1).date)}`
    : "7 ngày gần nhất";

  return (
    <Panel
      id="dashboard-chart-title"
      title="Lượt nhận diện theo ngày"
      description="Số bản ghi nhận diện đã lưu"
      action={<Badge><CalendarDays size={13} aria-hidden="true" />{range}</Badge>}
    >
      <div className="dashboard-chart-content" aria-busy={report.status === "loading"}>
        {report.status === "loading" && !report.data ? (
          <div className="dashboard-skeleton dashboard-chart-skeleton" aria-label="Đang tải biểu đồ" />
        ) : report.status === "error" ? (
          <EmptyState icon={CircleAlert} title="Biểu đồ chưa tải được" />
        ) : !hasActivity ? (
          <EmptyState icon={BarChart3} title="Chưa có lượt nhận diện" description="Dữ liệu sẽ xuất hiện khi hệ thống lưu kết quả nhận diện." />
        ) : (
          <>
            <ul className="sr-only" aria-label="Dữ liệu biểu đồ">
              {days.map(({ date, count }) => <li key={date}>{formatDate(date, true)}: {formatCount(count)} lượt</li>)}
            </ul>
            <div className="dashboard-chart" aria-hidden="true">
              <div className="dashboard-chart-axis">
                {ticks.map((tick) => <span key={tick}>{compactFormat.format(tick)}</span>)}
              </div>
              <div className="dashboard-chart-plot">
                <div className="dashboard-chart-grid">
                  {ticks.map((tick) => <span key={tick} />)}
                </div>
                {days.map(({ date, count }) => (
                  <div className="dashboard-chart-column" key={date} title={`${formatDate(date, true)}: ${formatCount(count)} lượt`}>
                    <div
                      className="dashboard-chart-bar"
                      data-empty={count === 0}
                      style={{ "--bar-height": `${count / max * 100}%` }}
                    >
                      <span>{compactFormat.format(count)}</span>
                    </div>
                    <span className="dashboard-chart-date">{formatDate(date)}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
      <div className="dashboard-chart-footer">
        <div>Nhận diện hôm nay <strong>{formatCount(report.data?.today_recognitions)}</strong></div>
        <div>Cần kiểm tra <strong>{formatCount(report.data?.review_needed)}</strong></div>
      </div>
    </Panel>
  );
}

function RecentActivity({ report }) {
  const items = report.data?.recent ?? [];

  return (
    <Panel
      id="dashboard-recent-title"
      title="Hoạt động nhận diện gần đây"
      description="Tối đa 5 kết quả mới nhất"
      action={<a className="dashboard-text-link" href="#history">Xem lịch sử <ArrowRight size={16} aria-hidden="true" /></a>}
    >
      <div aria-busy={report.status === "loading"}>
        {report.status === "loading" && !report.data ? (
          <div className="dashboard-loading-rows" aria-label="Đang tải hoạt động">
            {[1, 2, 3].map((row) => <div className="dashboard-skeleton" key={row} />)}
          </div>
        ) : report.status === "error" ? (
          <EmptyState icon={CircleAlert} title="Lịch sử gần đây chưa tải được" />
        ) : items.length === 0 ? (
          <EmptyState icon={History} title="Chưa có hoạt động nhận diện" description="Kết quả đã lưu sẽ xuất hiện tại đây." />
        ) : (
          <div className="dashboard-table-wrap">
            <table className="dashboard-table">
              <thead>
                <tr>
                  <th scope="col">Biển số</th>
                  <th scope="col">Độ tin cậy YOLO</th>
                  <th scope="col">Thời gian</th>
                  <th scope="col">Phương tiện</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const [date, time] = item.recognized_at?.split("T") ?? [];
                  const plate = item.plate_number === "UNKNOWN" ? "" : item.plate_number;

                  return (
                    <tr key={item.id}>
                      <td><strong>{plate || "Chưa đọc được"}</strong></td>
                      <td>{item.confidence == null ? "—" : `${numberFormat.format(Math.round(item.confidence * 1000) / 10)}%`}</td>
                      <td>{date ? <time dateTime={item.recognized_at}>{time?.slice(0, 5)} <span>{formatDate(date, true)}</span></time> : "—"}</td>
                      <td><Badge tone={item.linked_vehicle ? "green" : "neutral"}>{item.linked_vehicle ? "Đã liên kết" : "Chưa liên kết"}</Badge></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Panel>
  );
}

export default function Dashboard() {
  const [reports, setReports] = useState(initialReports);
  const [revision, setRevision] = useState(0);
  const [today, setToday] = useState(() => dateFormat.format(new Date()));

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]);

    async function loadReport(key, path) {
      let result;

      try {
        const response = await apiFetch(path, { signal });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        result = { data: await response.json(), status: "ready" };
      } catch {
        result = { data: null, status: "error" };
      }

      if (!controller.signal.aborted) {
        setReports((current) => ({ ...current, [key]: result }));
      }
    }

    for (const [key, path] of Object.entries(endpoints)) {
      void loadReport(key, path);
    }

    return () => controller.abort();
  }, [revision]);

  const { recognition, parking } = reports;
  const stats = recognition.data;
  const parkingStats = parking.data;
  const loading = recognition.status === "loading" || parking.status === "loading";
  const unavailable = [
    recognition.status === "error" && "nhận diện",
    parking.status === "error" && "bãi xe",
  ].filter(Boolean);
  const entries = parkingStats?.total_sessions;
  const exits = parkingStats?.completed_sessions;
  const parkingMoves = entries == null || exits == null ? null : entries + exits;

  function refresh() {
    setToday(dateFormat.format(new Date()));
    setReports((current) => ({
      recognition: { ...current.recognition, status: "loading" },
      parking: { ...current.parking, status: "loading" },
    }));
    setRevision((current) => current + 1);
  }

  return (
    <main className="dashboard">
      <PageHeading
        title="Tổng quan bãi xe"
        description="Theo dõi phương tiện, lượt ra vào và hoạt động nhận diện biển số."
        actions={(
          <>
            <div className="dashboard-today"><CalendarDays size={16} aria-hidden="true" />{today}</div>
            <button className="ui-button" type="button" onClick={refresh} disabled={loading}>
              <RefreshCw size={15} aria-hidden="true" className={loading ? "dashboard-spin" : ""} />
              {loading ? "Đang tải" : "Làm mới"}
            </button>
          </>
        )}
      />

      <section className="dashboard-hero" aria-labelledby="dashboard-hero-title">
        <div className="dashboard-hero-content">
          <h2 id="dashboard-hero-title">Vận hành bãi xe thông minh</h2>
          <p>Giám sát cổng vào, cổng ra và xác nhận lượt xe từ camera.</p>
          <a className="ui-button dashboard-camera-button" href="#camera">
            <Video size={17} aria-hidden="true" /> Mở camera trực tiếp <ArrowRight size={16} aria-hidden="true" />
          </a>
        </div>
        <div className="dashboard-hero-visual" aria-hidden="true">
          <div className="dashboard-hero-ring" />
          <div className="dashboard-hero-scan">
            <i /><i /><i /><i />
            <CarFront strokeWidth={1.35} />
          </div>
          <div className="dashboard-hero-signal"><ScanLine size={20} /></div>
        </div>
      </section>

      {unavailable.length > 0 && (
        <div className="dashboard-alert" role="alert">
          <CircleAlert size={19} aria-hidden="true" />
          <p>Không thể tải số liệu {unavailable.join(" và ")}. Chọn <strong>Làm mới</strong> để thử lại.</p>
        </div>
      )}

      <section className="dashboard-metrics" aria-label="Chỉ số vận hành">
        <MetricCard label="Tổng phương tiện" value={stats?.total_vehicles} loading={recognition.status === "loading"} note="Đã đăng ký trong hệ thống" icon={CarFront} tone="blue" />
        <MetricCard label="Xe đang trong bãi" value={parkingStats?.vehicles_inside} loading={parking.status === "loading"} note="Phiên gửi xe đang mở" icon={SquareParking} tone="green" />
        <MetricCard label="Tổng lượt nhận diện" value={stats?.total_recognitions} loading={recognition.status === "loading"} note="Bản ghi nhận diện đã lưu" icon={ScanLine} tone="violet" />
        <MetricCard label="Tổng lượt xe vào / ra" value={parkingMoves} loading={parking.status === "loading"} note={parkingMoves == null ? "Gộp các lượt vào và lượt ra" : `Vào ${formatCount(entries)} · Ra ${formatCount(exits)}`} icon={ArrowUpRight} tone="amber" />
      </section>

      <div className="dashboard-details">
        <RecognitionChart report={recognition} />
        <Panel id="dashboard-quick-title" title="Thao tác nhanh">
          <ul className="dashboard-quick-list">
            {quickActions.map(({ id, icon, label, tone }) => (
              <li key={id}>
                <a href={`#${id}`}>
                  <IconTile icon={icon} tone={tone} />
                  <span>{label}</span>
                  <ArrowUpRight size={17} aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        </Panel>
      </div>

      <RecentActivity report={recognition} />
    </main>
  );
}
