"use client";

import { useEffect, useRef, type KeyboardEvent, type PointerEvent, type RefObject } from "react";

interface JewellersLoupeProps {
  x: number;
  y: number;
  diameter: number;
  containerRef?: RefObject<HTMLDivElement | null>;
  activeLabel: string;
  ariaLabel?: string;
  interactive?: boolean;
  isDragging?: boolean;
  hidden?: boolean;
  onMove?: (nextX: number, nextY: number) => void;
  onDragStateChange?: (dragging: boolean) => void;
  onStepKey?: (dx: number, dy: number) => void;
  onSelectIndex?: (index: number) => void;
  onActivateSelected?: () => void;
  transitionMs?: number;
}

export function JewellersLoupe({
  x,
  y,
  diameter,
  containerRef,
  activeLabel,
  ariaLabel,
  interactive = true,
  isDragging = false,
  hidden = false,
  onMove,
  onDragStateChange,
  onStepKey,
  onSelectIndex,
  onActivateSelected,
  transitionMs = 0,
}: JewellersLoupeProps) {
  const dragOffsetRef = useRef<{ dx: number; dy: number }>({ dx: 0, dy: 0 });
  const activePointerRef = useRef<number | null>(null);
  const point = useRef({ x, y });
  const frame = useRef(0);
  const radius = diameter / 2;
  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  function clampToContainer(rawX: number, rawY: number): { nx: number; ny: number } {
    const el = containerRef?.current;
    if (!el) return { nx: rawX, ny: rawY };
    const rect = el.getBoundingClientRect();
    const pad = Math.min(radius * 0.45, 48);
    const nx = Math.min(Math.max(rawX, pad), Math.max(pad, rect.width - pad));
    const ny = Math.min(Math.max(rawY, pad), Math.max(pad, rect.height - pad));
    return { nx, ny };
  }

  function handlePointerDown(event: PointerEvent<HTMLDivElement>) {
    if (!interactive || !onMove || !containerRef?.current) return;
    event.stopPropagation();
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    activePointerRef.current = event.pointerId;

    const rect = containerRef.current.getBoundingClientRect();
    const pointerX = event.clientX - rect.left;
    const pointerY = event.clientY - rect.top;
    dragOffsetRef.current = { dx: pointerX - x, dy: pointerY - y };
    onDragStateChange?.(true);
  }

  function handlePointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!interactive || activePointerRef.current !== event.pointerId || !onMove || !containerRef?.current) {
      return;
    }
    const rect = containerRef.current.getBoundingClientRect();
    const rawX = event.clientX - rect.left - dragOffsetRef.current.dx;
    const rawY = event.clientY - rect.top - dragOffsetRef.current.dy;
    const { nx, ny } = clampToContainer(rawX, rawY);
    point.current = { x: nx, y: ny };
    if (frame.current) return;
    frame.current = requestAnimationFrame(() => {
      frame.current = 0;
      onMove(point.current.x, point.current.y);
    });
  }

  function handlePointerEnd(event: PointerEvent<HTMLDivElement>) {
    if (activePointerRef.current !== event.pointerId) return;
    activePointerRef.current = null;
    if (frame.current) {
      cancelAnimationFrame(frame.current);
      frame.current = 0;
      onMove?.(point.current.x, point.current.y);
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    onDragStateChange?.(false);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (!interactive) return;
    const step = event.shiftKey ? 56 : 24;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      onStepKey?.(-step, 0);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      onStepKey?.(step, 0);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      onStepKey?.(0, -step);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      onStepKey?.(0, step);
    } else if (event.key >= "1" && event.key <= "6") {
      event.preventDefault();
      onSelectIndex?.(Number(event.key) - 1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onActivateSelected?.();
    }
  }

  if (hidden) return null;

  return (
    <div
      data-loupe-handle="true"
      data-loupe-x={Math.round(x)}
      data-loupe-y={Math.round(y)}
      role={interactive ? "application" : undefined}
      tabIndex={interactive ? 0 : -1}
      aria-label={
        interactive
          ? ariaLabel ?? `Jeweller's loupe inspecting ${activeLabel}. Use arrow keys to move, keys 1 through 6 to jump between specimens, or Enter to open case file.`
          : undefined
      }
      aria-hidden={interactive ? undefined : true}
      onPointerDown={interactive ? handlePointerDown : undefined}
      onPointerMove={interactive ? handlePointerMove : undefined}
      onPointerUp={interactive ? handlePointerEnd : undefined}
      onPointerCancel={interactive ? handlePointerEnd : undefined}
      onKeyDown={interactive ? handleKeyDown : undefined}
      style={{
        width: `${diameter}px`,
        height: `${diameter}px`,
        transform: `translate3d(${x - radius}px, ${y - radius}px, 0)`,
        transition:
          !isDragging && transitionMs > 0
            ? `transform ${transitionMs}ms var(--ease-lens)`
            : "none",
        touchAction: interactive ? "none" : "auto",
        borderWidth: "1.5px",
        borderStyle: "solid",
        borderColor: "#7FFFD4",
        boxShadow:
          "0 0 0 2px rgba(11, 31, 28, 0.72), 0 14px 32px rgba(11, 31, 28, 0.20), inset 0 0 24px rgba(127, 255, 212, 0.16)",
      }}
      className={`absolute left-0 top-0 z-20 rounded-full select-none focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--aqua-deep)] ${
        interactive
          ? isDragging
            ? "cursor-grabbing"
            : "cursor-grab"
          : "pointer-events-none"
      }`}
    >
      <svg
        viewBox="0 0 180 180"
        className="pointer-events-none h-full w-full overflow-visible rounded-full"
        aria-hidden="true"
      >
        <defs>
          <radialGradient id="loupe-glass-sheen" cx="34%" cy="30%" r="68%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.24" />
            <stop offset="55%" stopColor="#7FFFD4" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#0A6F63" stopOpacity="0.10" />
          </radialGradient>
        </defs>

        <circle cx="90" cy="90" r="88" fill="url(#loupe-glass-sheen)" />

        <path
          d="M 32 54 A 74 74 0 0 1 114 20"
          fill="none"
          stroke="#FFFFFF"
          strokeWidth="2.5"
          strokeLinecap="round"
          opacity="0.58"
        />

        <g stroke="#0A6F63" strokeWidth="1.2" opacity="0.65">
          <line x1="90" y1="3" x2="90" y2="12" />
          <line x1="90" y1="168" x2="90" y2="177" />
          <line x1="3" y1="90" x2="12" y2="90" />
          <line x1="168" y1="90" x2="177" y2="90" />
        </g>

        <g stroke="#7FFFD4" strokeWidth="1" opacity="0.85">
          <line x1="90" y1="15" x2="90" y2="22" />
          <line x1="90" y1="158" x2="90" y2="165" />
          <line x1="15" y1="90" x2="22" y2="90" />
          <line x1="158" y1="90" x2="165" y2="90" />
        </g>

        <g transform="translate(152 152) rotate(45)">
          <rect
            x="-5"
            y="-4"
            width="28"
            height="10"
            rx="2"
            fill="#0B1F1C"
            stroke="#7FFFD4"
            strokeWidth="1.2"
          />
          <line x1="4" y1="-3" x2="4" y2="5" stroke="#7FFFD4" strokeWidth="1" opacity="0.7" />
          <line x1="10" y1="-3" x2="10" y2="5" stroke="#7FFFD4" strokeWidth="1" opacity="0.7" />
          <line x1="16" y1="-3" x2="16" y2="5" stroke="#7FFFD4" strokeWidth="1" opacity="0.7" />
        </g>
      </svg>
    </div>
  );
}
