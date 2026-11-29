import { useState } from "react";
import { CarFront, Pencil, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { apiFetch, errorMessage, readJson } from "./api";
import { Badge, Dialog, EmptyState, Feedback, Loading, PageHeading, Pagination, Panel } from "./components/ui";
import { useApiResource, usePagination } from "./useApiResource";

const vehicleTypes = {
  car: { label: "Ô tô", tone: "blue" },
  motorbike: { label: "Xe máy", tone: "violet" },
  other: { label: "Khác", tone: "neutral" },
};

function VehicleTypeOptions() {
  return Object.entries(vehicleTypes).map(([type, { label }]) => <option key={type} value={type}>{label}</option>);
}

function VehicleStatus({ plate, insidePlates, hasAllActiveSessions }) {
  if (insidePlates.has(plate)) return <Badge tone="green">Trong bãi</Badge>;
  if (hasAllActiveSessions) return <Badge>Ngoài bãi</Badge>;
  return <Badge>Chưa xác định</Badge>;
}

export default function Vehicles({ isAdmin = false }) {
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [type, setType] = useState("");
  const [editor, setEditor] = useState(null);
  const [message, setMessage] = useState("");
  const [actionError, setActionError] = useState("");
  const [saving, setSaving] = useState(false);

  const params = new URLSearchParams({ search: appliedSearch, limit: "500" });
  const vehicles = useApiResource(`/api/vehicles/?${params}`, "Không thể tải danh sách phương tiện.");
  const sessions = useApiResource("/api/parking/sessions?limit=500", "Không thể tải phiên gửi xe.");
  const parking = useApiResource("/api/parking/summary", "Không thể tải thống kê bãi xe.");

  const insidePlates = new Set((sessions.data ?? []).filter((item) => item.status === "IN").map((item) => item.plate_number));
  const hasAllActiveSessions = !!sessions.data && !sessions.loading && !parking.loading && parking.data?.vehicles_inside === insidePlates.size;
  const list = usePagination((vehicles.data ?? []).filter((vehicle) => !type || vehicle.vehicle_type === type));
  const busy = vehicles.loading || sessions.loading || parking.loading;

  function refresh() {
    vehicles.refresh();
    sessions.refresh();
    parking.refresh();
  }

  function openEditor(kind, vehicle = null) {
    setEditor({ kind, vehicle });
    setActionError("");
    setMessage("");
  }

  async function submit(event) {
    event.preventDefault();
    if (!isAdmin || !editor || saving) return;

    const { kind, vehicle } = editor;
    const fields = new FormData(event.currentTarget);
    const method = { create: "POST", edit: "PUT", delete: "DELETE" }[kind];
    const path = vehicle ? `/api/vehicles/${vehicle.id}` : "/api/vehicles/";
    const options = kind === "delete" ? { method } : {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        plate_number: fields.get("plate_number").trim(),
        vehicle_type: fields.get("vehicle_type"),
        owner_name: fields.get("owner_name"),
      }),
    };

    setSaving(true);
    setActionError("");

    try {
      await readJson(await apiFetch(path, options), "Không thể lưu thao tác với phương tiện.");
      setMessage({ create: "Đã đăng ký phương tiện.", edit: "Đã cập nhật phương tiện.", delete: "Đã xóa phương tiện." }[kind]);
      setEditor(null);

      if (kind !== "delete") {
        setSearch("");
        setAppliedSearch("");
        setType("");
        list.onChange(1);
      }

      refresh();
    } catch (error) {
      setActionError(errorMessage(error, "Thao tác thất bại."));
    } finally {
      setSaving(false);
    }
  }

  const editorTitle = editor ? { create: "Đăng ký phương tiện", edit: "Cập nhật phương tiện", delete: "Xác nhận xóa phương tiện" }[editor.kind] : "";
  const deleting = editor?.kind === "delete";
  const editingVehicle = editor?.vehicle;

  return (
    <main className="module-page">
      <PageHeading
        title="Quản lý phương tiện"
        description={isAdmin ? "Tra cứu và cập nhật hồ sơ phương tiện đã đăng ký." : "Tra cứu hồ sơ phương tiện đã đăng ký và trạng thái trong bãi."}
        actions={(
          <>
            <button className="ui-button" type="button" disabled={busy} onClick={refresh}>
              <RefreshCw size={16} aria-hidden="true" /> Làm mới
            </button>
            {isAdmin && (
              <button className="ui-button ui-button-primary" type="button" onClick={() => openEditor("create")}>
                <Plus size={17} aria-hidden="true" /> Đăng ký phương tiện
              </button>
            )}
          </>
        )}
      />
      <Feedback tone="success">{message}</Feedback>

      <Panel id="vehicles-list-title" title="Danh sách phương tiện" description="Hiển thị tối đa 500 hồ sơ phù hợp với biển số tìm kiếm.">
        <form className="ui-filters" onSubmit={(event) => {
          event.preventDefault();
          setAppliedSearch(search.trim());
          list.onChange(1);
        }}>
          <label className="ui-field ui-search-field">
            Biển số xe
            <input type="search" name="search" value={search} maxLength={30} placeholder="Nhập biển số để tìm kiếm" onChange={(event) => setSearch(event.target.value)} />
          </label>
          <div className="ui-field">
            <label htmlFor="vehicle-type-filter">Loại xe</label>
            <select id="vehicle-type-filter" value={type} onChange={(event) => {
              setType(event.target.value);
              list.onChange(1);
            }}>
              <option value="">Tất cả loại xe</option>
              <VehicleTypeOptions />
            </select>
          </div>
          <div className="module-actions">
            <button className="ui-button ui-button-primary" type="submit"><Search size={16} aria-hidden="true" /> Tìm kiếm</button>
            {(search || type || appliedSearch) && (
              <button className="ui-button" type="button" onClick={() => {
                setSearch("");
                setAppliedSearch("");
                setType("");
                list.onChange(1);
              }}>Xóa bộ lọc</button>
            )}
          </div>
        </form>

        <div aria-busy={vehicles.loading}>
          {vehicles.error && <div className="module-body"><Feedback>{vehicles.error}</Feedback></div>}
          {vehicles.loading && !vehicles.data ? (
            <Loading>Đang tải phương tiện</Loading>
          ) : !vehicles.error && list.total === 0 ? (
            <EmptyState icon={CarFront} title="Chưa có phương tiện phù hợp" />
          ) : list.total > 0 && (
            <>
              <div className="ui-table-wrap">
                <table className="ui-table ui-table-responsive">
                  <thead>
                    <tr>
                      <th scope="col">Biển số</th><th scope="col">Loại xe</th><th scope="col">Chủ phương tiện</th><th scope="col">Trạng thái bãi xe</th>
                      {isAdmin && <th scope="col">Thao tác</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {list.rows.map((vehicle) => {
                      const type = vehicleTypes[vehicle.vehicle_type];
                      return (
                        <tr key={vehicle.id}>
                          <td data-label="Biển số"><strong className="ui-mono">{vehicle.plate_number}</strong></td>
                          <td data-label="Loại xe"><Badge tone={type?.tone}>{type?.label ?? "Khác"}</Badge></td>
                          <td data-label="Chủ phương tiện">{vehicle.owner_name || "Chưa cập nhật"}</td>
                          <td data-label="Trạng thái bãi xe"><VehicleStatus plate={vehicle.plate_number} insidePlates={insidePlates} hasAllActiveSessions={hasAllActiveSessions} /></td>
                          {isAdmin && (
                            <td data-label="Thao tác">
                              <div className="module-actions">
                                <button className="ui-icon-button" type="button" aria-label={`Sửa xe ${vehicle.plate_number}`} title="Sửa phương tiện" onClick={() => openEditor("edit", vehicle)}><Pencil size={16} aria-hidden="true" /></button>
                                <button className="ui-icon-button" type="button" aria-label={`Xóa xe ${vehicle.plate_number}`} title="Xóa phương tiện" onClick={() => openEditor("delete", vehicle)}><Trash2 size={16} aria-hidden="true" /></button>
                              </div>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {(sessions.error || parking.error) && (
                <div className="module-body"><Feedback tone="warning">Không thể xác minh đầy đủ trạng thái bãi xe.</Feedback></div>
              )}
              <Pagination {...list} />
            </>
          )}
        </div>
      </Panel>

      {isAdmin && editor && (
        <Dialog title={editorTitle} busy={saving} onDismiss={() => setEditor(null)}>
          <form onSubmit={submit} aria-busy={saving}>
            {deleting ? (
              <p>Bạn có muốn xóa hồ sơ của xe <strong className="ui-mono">{editingVehicle.plate_number}</strong>?</p>
            ) : (
              <>
                <label className="ui-field">
                  Biển số xe
                  <input name="plate_number" defaultValue={editingVehicle?.plate_number} autoCapitalize="characters" maxLength={30} required disabled={saving} />
                </label>
                <div className="ui-field">
                  <label htmlFor="vehicle-type">Loại phương tiện</label>
                  <select id="vehicle-type" name="vehicle_type" defaultValue={editingVehicle ? (vehicleTypes[editingVehicle.vehicle_type] ? editingVehicle.vehicle_type : "") : "motorbike"} required disabled={saving}>
                    <option value="" disabled>Chọn loại xe</option>
                    <VehicleTypeOptions />
                  </select>
                </div>
                <label className="ui-field">
                  Chủ phương tiện (không bắt buộc)
                  <input name="owner_name" defaultValue={editingVehicle?.owner_name ?? ""} maxLength={100} disabled={saving} />
                </label>
              </>
            )}
            <Feedback>{actionError}</Feedback>
            <div className="module-actions">
              <button className="ui-button" type="button" disabled={saving} onClick={() => setEditor(null)}>Hủy</button>
              <button className={`ui-button ${deleting ? "ui-button-danger" : "ui-button-primary"}`} type="submit" disabled={saving}>
                {saving ? "Đang xử lý…" : deleting ? "Xóa phương tiện" : "Lưu phương tiện"}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </main>
  );
}
