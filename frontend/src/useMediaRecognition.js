import { useEffect, useRef, useState } from "react";
import { apiFetch, errorMessage, readJson } from "./api";

export function useMediaRecognition({ path, validate, fallback }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const request = useRef(null);

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  useEffect(() => () => request.current?.abort(), []);

  function selectFile(nextFile) {
    if (request.current) return;
    const validationError = nextFile ? validate(nextFile) : "";
    const selected = validationError ? null : nextFile;
    setFile(selected);
    setPreview(selected ? URL.createObjectURL(selected) : "");
    setResult(null);
    setError(validationError);
  }

  async function recognize() {
    if (!file || request.current) return;

    const controller = new AbortController();
    request.current = controller;
    const body = new FormData();
    body.append("file", file);
    setResult(null);
    setError("");
    setLoading(true);

    try {
      const response = await apiFetch(path, { method: "POST", body, signal: controller.signal });
      const data = await readJson(response, fallback);
      if (!controller.signal.aborted) setResult(data);
    } catch (error) {
      if (!controller.signal.aborted) setError(errorMessage(error, fallback));
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return { file, preview, result, error, loading, selectFile, recognize };
}
