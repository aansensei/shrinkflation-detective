"use client";

import { useEffect, useState } from "react";
import { fetchText } from "@/lib/fetchText";
import { withBasePath } from "@/lib/basePath";
import { isPackageSizeStudy, type PackageSizeStudy } from "@/lib/packageSizeStudy";

export type PackageSizeStudyState =
  | { status: "loading"; data: null }
  | { status: "ready"; data: PackageSizeStudy }
  | { status: "unavailable"; data: null };

export function usePackageSizeStudy(): PackageSizeStudyState {
  const [state, setState] = useState<PackageSizeStudyState>({
    status: "loading",
    data: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    fetchText(withBasePath("/data/package-size-study.json"), {
      signal: controller.signal,
    })
      .then((raw) => JSON.parse(raw) as unknown)
      .then((payload) => {
        if (!isPackageSizeStudy(payload)) {
          throw new Error("Invalid study artifact schema");
        }
        if (!controller.signal.aborted) {
          setState({ status: "ready", data: payload });
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setState({ status: "unavailable", data: null });
        }
      });

    return () => controller.abort();
  }, []);

  return state;
}
