import { useId, useRef, useState } from "react";
import { CloudUpload, FileCheck2, LoaderCircle, ScanLine, Trash2 } from "lucide-react";
import { Feedback, Panel } from "./ui";
import "./MediaUpload.css";

export default function MediaUpload({ media, title, accept, help, selectLabel, busyLabel, children }) {
  const titleId = useId();
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const { file, loading, error, selectFile, recognize } = media;

  return (
    <Panel id={titleId} title={title}>
      <div className="module-body">
        <div
          className="media-dropzone"
          data-dragging={dragging && !loading}
          data-selected={!!file}
          onDragOver={(event) => {
            event.preventDefault();
            event.dataTransfer.dropEffect = loading ? "none" : "copy";
            if (!loading) setDragging(true);
          }}
          onDragLeave={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
          }}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            const dropped = event.dataTransfer.files[0];
            if (dropped && !loading) selectFile(dropped);
          }}
        >
          <input
            ref={inputRef}
            type="file"
            accept={accept}
            aria-label={selectLabel}
            hidden
            disabled={loading}
            onChange={(event) => {
              const selected = event.target.files[0];
              if (selected) selectFile(selected);
              event.target.value = "";
            }}
          />
          <CloudUpload size={29} strokeWidth={1.65} aria-hidden="true" />
          <p>{file ? "Kéo thả để thay tệp" : "Kéo thả tệp vào đây"}</p>
          {!file && <span>{help}</span>}
          <button className="ui-button" type="button" onClick={() => inputRef.current?.click()} disabled={loading}>
            {file ? "Đổi tệp" : selectLabel}
          </button>
        </div>

        {file && (
          <div className="media-file">
            <FileCheck2 size={18} aria-hidden="true" />
            <span>{file.name}</span>
            <button className="ui-icon-button" type="button" aria-label="Bỏ tệp đã chọn" disabled={loading} onClick={() => selectFile(null)}>
              <Trash2 size={16} aria-hidden="true" />
            </button>
          </div>
        )}

        {children}
        <Feedback>{error}</Feedback>
        <button className="ui-button ui-button-primary media-submit" type="button" disabled={!file || loading} onClick={recognize}>
          {loading ? <LoaderCircle className="ui-spin" size={17} aria-hidden="true" /> : <ScanLine size={17} aria-hidden="true" />}
          {loading ? busyLabel : "Bắt đầu nhận diện"}
        </button>
      </div>
    </Panel>
  );
}
