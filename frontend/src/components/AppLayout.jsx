import { useEffect, useRef, useState } from "react";
import { ChevronRight, LogOut, Menu, ScanLine, X } from "lucide-react";
import { apiFetch } from "../api";
import { navigationGroups, pageLabels } from "../navigation";
import "../App.css";

const healthLabels = {
  checking: "Đang kiểm tra kết nối",
  online: "API trực tuyến",
  offline: "Mất kết nối API",
};

function Sidebar({ page, onNavigate, themeToggle }) {
  return (
    <>
      <a className="shell-brand" href="#dashboard" onClick={onNavigate}>
        <span className="shell-brand-icon"><ScanLine size={23} aria-hidden="true" /></span>
        <span><strong>Plate AI</strong><small>Quản lý bãi xe</small></span>
      </a>

      <nav className="shell-nav" aria-label="Điều hướng chính">
        {navigationGroups.map(({ label, items }) => (
          <div className="shell-nav-group" key={label}>
            <p>{label}</p>
            {items.map(({ id, label: name, icon: Icon }) => (
              <a key={id} href={`#${id}`} onClick={onNavigate} aria-current={page === id ? "page" : undefined}>
                <Icon size={18} aria-hidden="true" />
                <span>{name}</span>
              </a>
            ))}
          </div>
        ))}
      </nav>
      <div className="shell-preferences">{themeToggle}</div>
    </>
  );
}

function SystemStatus() {
  const [status, setStatus] = useState("checking");

  useEffect(() => {
    const controller = new AbortController();
    let nextCheck;

    async function check() {
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(6000)]);
        const response = await apiFetch("/api/health", { signal });
        const data = response.ok ? await response.json() : null;

        if (!controller.signal.aborted) setStatus(data?.status === "ok" ? "online" : "offline");
      } catch {
        if (!controller.signal.aborted) setStatus("offline");
      } finally {
        if (!controller.signal.aborted) nextCheck = window.setTimeout(check, 45000);
      }
    }

    void check();

    return () => {
      controller.abort();
      window.clearTimeout(nextCheck);
    };
  }, []);

  return (
    <span className="shell-health" data-status={status} role="status" title={healthLabels[status]}>
      <span className="shell-health-dot" aria-hidden="true" />
      <span className="shell-health-label">{healthLabels[status]}</span>
    </span>
  );
}

export default function AppLayout({ page, account, onLogout, themeToggle, children }) {
  const dialogRef = useRef(null);
  const contentRef = useRef(null);
  const previousPage = useRef(page);
  const username = account.username || "Tài khoản";
  const roleLabel = { admin: "Quản trị viên", staff: "Nhân viên" }[account.role] ?? "Đang xác minh";
  const initials = username.slice(0, 2).toLocaleUpperCase("vi-VN");

  useEffect(() => {
    if (previousPage.current === page) return;
    previousPage.current = page;
    dialogRef.current?.close();
    window.scrollTo(0, 0);
    contentRef.current?.focus({ preventScroll: true });
  }, [page]);

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 901px)");
    function closeOnDesktop(event) {
      if (event.matches) dialogRef.current?.close();
    }

    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  function closeMenu() {
    dialogRef.current?.close();
  }

  return (
    <div className="app-shell">
      <button className="shell-skip" type="button" onClick={() => contentRef.current?.focus()}>
        Đến nội dung chính
      </button>

      <aside className="shell-sidebar">
        <Sidebar page={page} themeToggle={themeToggle} />
      </aside>

      <dialog className="shell-drawer" aria-label="Menu điều hướng" ref={dialogRef} onClick={(event) => {
        if (event.target === event.currentTarget) closeMenu();
      }}>
        <div className="shell-drawer-content">
          <button className="shell-drawer-close" type="button" aria-label="Đóng menu" onClick={closeMenu}>
            <X size={20} aria-hidden="true" />
          </button>
          <Sidebar page={page} onNavigate={closeMenu} themeToggle={themeToggle} />
        </div>
      </dialog>

      <div className="shell-workspace">
        <header className="shell-topbar">
          <div className="shell-topbar-start">
            <button className="ui-icon-button shell-menu-button" type="button" aria-label="Mở menu điều hướng" aria-haspopup="dialog" onClick={() => dialogRef.current?.showModal()}>
              <Menu size={21} aria-hidden="true" />
            </button>

            <div className="shell-location">
              <span>Bãi xe thông minh</span>
              <ChevronRight size={14} aria-hidden="true" />
              <strong>{pageLabels[page]}</strong>
            </div>
          </div>

          <div className="shell-topbar-end">
            <SystemStatus />
            <div className="shell-account" aria-label={`${username}, ${roleLabel}`}>
              <span className="shell-avatar" aria-hidden="true">{initials}</span>
              <span className="shell-account-text"><strong>{username}</strong><small>{roleLabel}</small></span>
            </div>
            <button className="ui-icon-button shell-logout" type="button" aria-label="Đăng xuất" title="Đăng xuất" onClick={onLogout}>
              <LogOut size={19} aria-hidden="true" />
            </button>
          </div>
        </header>

        <div className="shell-content" ref={contentRef} tabIndex={-1}>
          {children}
        </div>
      </div>
    </div>
  );
}
