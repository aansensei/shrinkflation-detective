"use client";

import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "@/hooks/useReducedMotion";

function easeOutCubic(t: number): number {
  const c = Math.min(1, Math.max(0, t));
  return 1 - (1 - c) ** 3;
}

function lerpArrays(from: number[], to: number[], t: number): number[] {
  if (from.length !== to.length) return to;
  return to.map((v, i) => (from[i] ?? 0) + (v - (from[i] ?? 0)) * t);
}

const DEFAULT_DURATION_MS = 220;

/**
 * Smoothly interpolates numeric arrays between targets; jumps immediately when
 * `shape` changes or when reduced motion is preferred.
 */
export function useTween(
  target: number[],
  shape: string,
  durationMs = DEFAULT_DURATION_MS,
): number[] {
  const reduced = useReducedMotion();
  const [shown, setShown] = useState<number[]>(target);
  const shownRef = useRef<number[]>(target);
  const shapeRef = useRef<string>(shape);
  const targetKey = target.join(",");

  useEffect(() => {
    const goal = targetKey === "" ? [] : targetKey.split(",").map(Number);
    if (shape !== shapeRef.current || reduced || shownRef.current.join(",") === targetKey) {
      shapeRef.current = shape;
      shownRef.current = goal;
      setShown(goal);
      return;
    }

    const from = shownRef.current;
    const start = performance.now();
    let frame = 0;

    const step = (now: number) => {
      const progress = easeOutCubic((now - start) / durationMs);
      const next = lerpArrays(from, goal, progress);
      shownRef.current = next;
      setShown(next);
      if (now - start < durationMs) {
        frame = requestAnimationFrame(step);
      } else {
        shownRef.current = goal;
        setShown(goal);
      }
    };

    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [targetKey, shape, reduced, durationMs]);

  return shape === shapeRef.current ? shown : target;
}
