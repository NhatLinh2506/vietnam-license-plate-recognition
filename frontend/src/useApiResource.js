import { useEffect, useState } from "react";
import { apiFetch, errorMessage, readJson } from "./api";

export function useApiResource(path, fallback) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)]);

    async function load() {
      try {
        const data = await readJson(await apiFetch(path, { signal }), fallback);
        if (!controller.signal.aborted) setState({ path, revision, data, error: "" });
      } catch (error) {
        if (!controller.signal.aborted) {
          setState({ path, revision, data: null, error: signal.aborted ? "Máy chủ phản hồi quá lâu. Vui lòng thử lại." : errorMessage(error, fallback) });
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [path, fallback, revision]);

  const current = state?.path === path ? state : null;
  const loading = current?.revision !== revision;

  return {
    data: current?.data ?? null,
    error: loading ? "" : current.error,
    loading,
    refresh: () => setRevision((value) => value + 1),
  };
}

export function usePagination(items, pageSize = 10) {
  const [selectedPage, setPage] = useState(1);
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const page = Math.min(selectedPage, pageCount);

  return {
    page,
    pageCount,
    total: items.length,
    onChange: setPage,
    rows: items.slice((page - 1) * pageSize, page * pageSize),
  };
}
