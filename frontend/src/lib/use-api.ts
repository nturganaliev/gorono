"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "./api";

type State<T> = { path: string; data?: T; error?: unknown };

/** Loads `path`; `reload` keeps showing the old data until the new data arrives. */
export function useApi<T>(path: string) {
  const [state, setState] = useState<State<T>>({ path });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    apiFetch<T>(path).then(
      (data) => active && setState({ path, data }),
      (error: unknown) => active && setState({ path, error }),
    );
    return () => {
      active = false;
    };
  }, [path, version]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);
  const current = state.path === path ? state : { path };
  // `latest` is what was there before while another path is loading.
  return { data: current.data, latest: state.data, error: current.error, reload };
}
