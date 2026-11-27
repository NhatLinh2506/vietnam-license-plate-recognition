import { useEffect, useState } from "react";
import "./Vehicles.css";
import { apiFetch } from "./api";
const API_URL = "http://127.0.0.1:8000/api/vehicles";

const emptyForm = {
  plate_number: "",
  vehicle_type: "motorbike",
  owner_name: "",
};

const typeLabels = {
  car: "Ô tô",
  motorbike: "Xe máy",
  other: "Khác",
};

function Vehicles() {
  const [vehicles, setVehicles] = useState([]);
  const [form, setForm] = useState({ ...emptyForm });
  const [editingId, setEditingId] = useState(null);

  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [reload, setReload] = useState(0);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // ====================================
  // 1. LẤY DANH SÁCH PHƯƠNG TIỆN
  // ====================================

  useEffect(() => {
    const controller = new AbortController();

    async function loadVehicles() {
      setLoading(true);
      setError("");

      try {
        const params = new URLSearchParams({
          search: appliedSearch,
          limit: "500",
        });

        const response = await apiFetch(`/api/vehicles/?${params.toString()}`, {
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error("Không thể tải danh sách xe");
        }

        const data = await response.json();
        setVehicles(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err.message);
          setVehicles([]);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadVehicles();

    return () => controller.abort();
  }, [appliedSearch, reload]);

  // ====================================
  // 2. THAY ĐỔI FORM
  // ====================================

  function handleChange(event) {
    const { name, value } = event.target;

    setForm((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  // ====================================
  // 3. THÊM HOẶC SỬA PHƯƠNG TIỆN
  // ====================================

  async function handleSubmit(event) {
    event.preventDefault();

    setSaving(true);
    setError("");
    setMessage("");

    const isEditing = editingId !== null;

    const url = isEditing ? `/api/vehicles/${editingId}` : "/api/vehicles/";

    try {
      const response = await apiFetch(url, {
        method: isEditing ? "PUT" : "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(form),
      });

      const data = await response.json();

      if (!response.ok) {
        const detail = Array.isArray(data.detail)
          ? data.detail.map((x) => x.msg).join("; ")
          : data.detail;

        throw new Error(detail || "Không thể lưu phương tiện");
      }

      setMessage(
        isEditing
          ? "Cập nhật phương tiện thành công!"
          : "Đăng ký phương tiện thành công!",
      );

      setForm({ ...emptyForm });
      setEditingId(null);

      // Hiển thị lại danh sách đầy đủ
      setSearch("");
      setAppliedSearch("");
      setReload((value) => value + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }

    // ====================================
    // 4. CHỌN PHƯƠNG TIỆN ĐỂ SỬA
    // ====================================

    function handleEdit(vehicle) {
      setEditingId(vehicle.id);

      setForm({
        plate_number: vehicle.plate_number,
        vehicle_type: vehicle.vehicle_type,
        owner_name: vehicle.owner_name || "",
      });

      setMessage("");
      setError("");
    }
  }
  // ====================================
  // 5. XÓA PHƯƠNG TIỆN
  // ====================================

  async function Vehicles({ isAdmin = false }) {
    const confirmed = window.confirm(
      `Bạn có chắc muốn xóa xe ${vehicle.plate_number}?`,
    );

    if (!confirmed) return;

    setError("");
    setMessage("");

    try {
      const response = await apiFetch(`/api/vehicles/${vehicle.id}`, {
        method: "DELETE",
      });

      if (!response.ok) {
        throw new Error("Không thể xóa phương tiện");
      }

      if (editingId === vehicle.id) {
        setEditingId(null);
        setForm({ ...emptyForm });
      }

      setMessage("Xóa phương tiện thành công!");
      setReload((value) => value + 1);
    } catch (err) {
      setError(err.message);
    }
  }

  function handleCancel() {
    setEditingId(null);
    setForm({ ...emptyForm });
    setError("");
  }

  // ====================================
  // 6. GIAO DIỆN
  // ====================================

  return (
    <main className="vehicles-page">
      <section className="vehicles-card">
        <h2>Quản lý phương tiện</h2>
        <p>Đăng ký, cập nhật và tra cứu phương tiện trong hệ thống.</p>

        <div className="vehicles-stat">
          <strong>{vehicles.length}</strong>
          <span>phương tiện đang hiển thị</span>
        </div>
      </section>

      <section className="vehicles-card">
        <h2>
          {editingId !== null
            ? "Cập nhật phương tiện"
            : "Đăng ký phương tiện mới"}
        </h2>

        <form className="vehicle-form" onSubmit={handleSubmit}>
          <label>
            Biển số xe *
            <input
              name="plate_number"
              value={form.plate_number}
              onChange={handleChange}
              placeholder="Ví dụ: 51A-005.30"
              maxLength={30}
              required
            />
          </label>

          <label>
            Loại phương tiện *
            <select
              name="vehicle_type"
              value={form.vehicle_type}
              onChange={handleChange}
            >
              <option value="motorbike">Xe máy</option>
              <option value="car">Ô tô</option>
              <option value="other">Khác</option>
            </select>
          </label>

          <label>
            Chủ phương tiện
            <input
              name="owner_name"
              value={form.owner_name}
              onChange={handleChange}
              placeholder="Nhập tên chủ phương tiện"
              maxLength={100}
            />
          </label>

          <div className="vehicle-actions">
            <button type="submit" disabled={saving}>
              {saving
                ? "Đang lưu..."
                : editingId !== null
                  ? "Lưu thay đổi"
                  : "Đăng ký phương tiện"}
            </button>

            {editingId !== null && (
              <button
                type="button"
                className="secondary-button"
                onClick={handleCancel}
              >
                Hủy sửa
              </button>
            )}
          </div>
        </form>

        {error && <p className="vehicle-error">{error}</p>}

        {message && <p className="vehicle-success">{message}</p>}
      </section>

      <section className="vehicles-card">
        <h2>Danh sách phương tiện</h2>

        <form
          className="vehicles-search"
          onSubmit={(event) => {
            event.preventDefault();
            setAppliedSearch(search);
          }}
        >
          <input
            type="text"
            placeholder="Tìm kiếm theo biển số xe..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />

          <button type="submit">Tìm kiếm</button>

          <button
            type="button"
            className="secondary-button"
            onClick={() => {
              setSearch("");
              setAppliedSearch("");
              setReload((n) => n + 1);
            }}
          >
            Làm mới
          </button>
        </form>

        {loading && <p>Đang tải danh sách...</p>}

        {!loading && vehicles.length === 0 && (
          <p>Chưa có phương tiện phù hợp.</p>
        )}

        {!loading && vehicles.length > 0 && (
          <div className="vehicle-table-wrap">
            <table className="vehicle-table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Biển số</th>
                  <th>Loại xe</th>
                  <th>Chủ phương tiện</th>
                  <th>Thao tác</th>
                </tr>
              </thead>

              <tbody>
                {vehicles.map((vehicle) => (
                  <tr key={vehicle.id}>
                    <td>{vehicle.id}</td>

                    <td>
                      <strong>{vehicle.plate_number}</strong>
                    </td>

                    <td>
                      {typeLabels[vehicle.vehicle_type] || vehicle.vehicle_type}
                    </td>

                    <td>{vehicle.owner_name || "Chưa cập nhật"}</td>

                    <td>
                      <div className="vehicle-row-actions">
                        <button
                          type="button"
                          onClick={() => handleEdit(vehicle)}
                        >
                          Sửa
                        </button>

                        <button
                          type="button"
                          className="delete-button"
                          onClick={() => handleDelete(vehicle)}
                        >
                          Xóa
                        </button>
                      </div>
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

export default Vehicles;
