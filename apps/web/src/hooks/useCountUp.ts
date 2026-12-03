"use client";

import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "@/hooks/useReducedMotion";

function easeOutCubic(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return 1 - (1 - c) ** 3;
}

const DURATION_MS = 700;

/**
 * Animates a scalar number toward `target` over 700 ms, or jumps directly when
 * reduced motion is requested.
 */
export function useCountUp(target: number): number {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState<number>(target);
  const shownRef = useRef<number>(target);
  const hasMountedRef = useRef(false);

  useEffect(() => {
    if (!hasMountedRef.current) {
      hasMountedRef.current = true;
      if (reduced) {
        shownRef.current = target;
        setShown(target);
        return;
      }
      shownRef.current = 0;
    }

    if (reduced || shownRef.current === target) {
      shownRef.current = target;
      setShown(target);
      return;
    }

    const from = shownRef.current;
    const start = performance.now();
    let frame = 0;

    const step = (now: number) => {
      const t = easeOutCubic((now - start) / DURATION_MS);
      const next = from + (target - from) * t;
      shownRef.current = next;
      setShown(next);
      if (t < 1) frame = requestAnimationFrame(step);
    };

    frame = requestAnimationFrame(step);
    // Background tabs pause rAF; settle timeout ensures the final value always lands.
    const settle = window.setTimeout(() => {
      shownRef.current = target;
      setShown(target);
    }, DURATION_MS + 100);

    return () => {
      cancelAnimationFrame(frame);
      window.clearTimeout(settle);
    };
  }, [target, reduced]);

  return shown;
}
