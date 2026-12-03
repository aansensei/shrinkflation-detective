import { type ReactNode, ViewTransition } from "react";

const motion = {
  default: "screen-fade",
  "case-previous": "case-previous",
  "case-next": "case-next",
};

export default function ScreenTemplate({ children }: { children: ReactNode }) {
  return (
    <ViewTransition enter={motion} exit={motion} default="none">
      <div className="min-w-0">{children}</div>
    </ViewTransition>
  );
}
