import { useEffect, useState } from "react";
import { ImageOff, Maximize2, RotateCw } from "lucide-react";
import { apiFetch } from "./api";
import { Dialog } from "./components/ui";

export default function ProtectedImage({ path, label }) {
  const [image, setImage] = useState(null);
  const [revision, setRevision] = useState(0);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    if (!path) return;

    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]);
    let objectUrl;

    async function load() {
      try {
        const response = await apiFetch(path, { signal });
        if (!response.ok) throw new Error("Không thể tải ảnh phương tiện.");
        const blob = await response.blob();
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setImage({ path, revision, url: objectUrl });
        }
      } catch {
        if (!controller.signal.aborted) setImage({ path, revision, url: "" });
      }
    }

    void load();
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path, revision]);

  if (!path) return <span className="history-image-placeholder"><ImageOff size={18} aria-hidden="true" /> Không có ảnh</span>;
  const current = image?.path === path && image.revision === revision ? image : null;

  if (!current) return <span className="history-image-placeholder">Đang tải ảnh…</span>;

  if (!current.url) {
    return (
      <button className="ui-button history-image-retry" type="button" onClick={() => setRevision((value) => value + 1)}>
        <RotateCw size={15} aria-hidden="true" /> Tải lại ảnh
      </button>
    );
  }

  return (
    <>
      <button className="history-thumbnail" type="button" aria-label={`Xem ảnh phương tiện · ${label}`} onClick={() => setExpanded(true)}>
        <img src={current.url} alt="" onError={() => setImage({ ...current, url: "" })} />
        <Maximize2 size={14} aria-hidden="true" />
      </button>
      {expanded && (
        <Dialog title={`Ảnh phương tiện · ${label}`} onDismiss={() => setExpanded(false)} wide>
          <img className="history-detail-photo" src={current.url} alt={`Ảnh phương tiện · ${label}`} />
        </Dialog>
      )}
    </>
  );
}
