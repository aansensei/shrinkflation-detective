"use client";

import { type ReactNode, useEffect, useRef } from "react";

interface BottomSheetProps {
  open: boolean;
  onClose: () => void;
  label: string;
  children: ReactNode;
}

export function BottomSheet({ open, onClose, label, children }: BottomSheetProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const start = useRef<number | null>(null);

  useEffect(() => {
    const element = dialog.current;
    if (!open || !element) return;
    const previous = document.activeElement;
    const root = document.documentElement;
    const body = document.body;
    element.showModal();
    root.classList.add("sheet-open");
    body.classList.add("sheet-open");
    (element.querySelector<HTMLElement>("[data-initial-focus]") ?? element).focus();
    return () => {
      element.close();
      root.classList.remove("sheet-open");
      body.classList.remove("sheet-open");
      if (previous instanceof HTMLElement) previous.focus({ preventScroll: true });
    };
  }, [open]);

  if (!open) return null;

  return (
    <dialog
      ref={dialog}
      aria-label={label}
      className="bottom-sheet"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          const bounds = event.currentTarget.getBoundingClientRect();
          if (event.clientY < bounds.top || event.clientY > bounds.bottom ||
              event.clientX < bounds.left || event.clientX > bounds.right) onClose();
        }
      }}
    >
      <div
        className="sheet-handle"
        aria-hidden="true"
        onPointerDown={(event) => {
          start.current = event.clientY;
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (start.current !== null) {
            dialog.current?.style.setProperty("--sheet-drag", `${Math.max(0, event.clientY - start.current)}px`);
          }
        }}
        onPointerUp={(event) => {
          const distance = start.current === null ? 0 : event.clientY - start.current;
          start.current = null;
          dialog.current?.style.removeProperty("--sheet-drag");
          if (distance > 64) onClose();
        }}
        onPointerCancel={() => {
          start.current = null;
          dialog.current?.style.removeProperty("--sheet-drag");
        }}
      />
      {children}
    </dialog>
  );
}
