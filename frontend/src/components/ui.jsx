import { useEffect, useId, useRef } from "react";
import { ChevronLeft, ChevronRight, CircleAlert, CircleCheck, LoaderCircle, X } from "lucide-react";
import "./ui.css";

export function PageHeading({ title, description, actions }) {
  return (
    <header className="ui-page-heading">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="ui-page-actions">{actions}</div>}
    </header>
  );
}

export function Panel({ id, title, description, action, className = "", children }) {
  return (
    <section className={`ui-panel ${className}`} aria-labelledby={id}>
      <div className="ui-panel-heading">
        <div>
          <h2 id={id}>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function IconTile({ icon: Icon, tone = "blue" }) {
  return <span className={`ui-icon-tile tone-${tone}`}><Icon size={20} aria-hidden="true" /></span>;
}

export function Badge({ tone = "neutral", children }) {
  return <span className={`ui-badge tone-${tone}`}>{children}</span>;
}

export function EmptyState({ icon: Icon, title, description }) {
  return (
    <div className="ui-empty">
      <IconTile icon={Icon} tone="neutral" />
      <p><strong>{title}</strong></p>
      {description && <p>{description}</p>}
    </div>
  );
}
export function Feedback({ children, tone = "error" }) {
  if (!children) return null;

  const success = tone === "success";
  const Icon = success ? CircleCheck : CircleAlert;

  return (
    <div className={`ui-feedback ui-feedback-${tone}`} role={success ? "status" : "alert"}>
      <Icon size={18} aria-hidden="true" />
      <p>{children}</p>
    </div>
  );
}

export function Loading({ children }) {
  return (
    <p className="ui-loading" role="status">
      <LoaderCircle className="ui-spin" size={19} aria-hidden="true" />
      {children}
    </p>
  );
}

export function Dialog({ title, onDismiss, busy = false, wide = false, children }) {
  const ref = useRef(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  function dismiss() {
    if (!busy) onDismiss();
  }

  return (
    <dialog
      ref={ref}
      className={`ui-dialog${wide ? " ui-dialog-wide" : ""}`}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        dismiss();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) dismiss();
      }}
    >
      <div className="ui-dialog-content">
        <header>
          <h2 id={titleId}>{title}</h2>
          <button className="ui-icon-button" type="button" onClick={dismiss} disabled={busy} aria-label="Đóng">
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

export function Pagination({ page, pageCount, total, onChange }) {
  if (!total) return null;

  return (
    <div className="ui-pagination">
      <span>{total.toLocaleString("vi-VN")} kết quả</span>
      {pageCount > 1 && (
        <nav aria-label="Phân trang">
          <button className="ui-icon-button" type="button" aria-label="Trang trước" disabled={page <= 1} onClick={() => onChange(page - 1)}>
            <ChevronLeft size={17} aria-hidden="true" />
          </button>
          <span>Trang {page} / {pageCount}</span>
          <button className="ui-icon-button" type="button" aria-label="Trang sau" disabled={page >= pageCount} onClick={() => onChange(page + 1)}>
            <ChevronRight size={17} aria-hidden="true" />
          </button>
        </nav>
      )}
    </div>
  );
}
