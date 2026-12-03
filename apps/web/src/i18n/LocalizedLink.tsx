"use client";

import Link from "next/link";
import type { ComponentProps } from "react";
import { useI18n } from "@/i18n/context";

export function LocalizedLink({ href, ...props }: ComponentProps<typeof Link>) {
  const { href: localize } = useI18n();
  return <Link href={typeof href === "string" ? localize(href) : href} {...props} />;
}
