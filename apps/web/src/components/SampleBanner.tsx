"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BottomSheet } from "@/components/BottomSheet";
import { Icon } from "@/components/Icon";

export function SampleBanner({ visible }: { visible: boolean }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  if (!visible || /^\/(?:vi\/)?history\/?$/.test(pathname)) return null;

  return <>
    <button className="sample-badge btn-flat" type="button" aria-haspopup="dialog" aria-expanded={open}
      onClick={() => setOpen(true)}>
      <Icon name="info" size={16} />
      <span>Sample data</span>
    </button>
    <BottomSheet open={open} onClose={() => setOpen(false)} label="Sample data">
      <div className="sheet-heading">
        <h2>Sample data</h2>
        <button data-initial-focus type="button" className="btn-flat" onClick={() => setOpen(false)}
          aria-label="Close sample notice"><Icon name="close" size={16} /></button>
      </div>
      <p className="px-4 pb-2 text-sm">Catalog products, brands, retailers and figures are fictional. The opening story illustrates a real observation in Ho Chi Minh City.</p>
      <Link href="/about#disclaimer" onClick={() => setOpen(false)} className="btn-flat mx-4 mb-4">Sources and disclaimer</Link>
    </BottomSheet>
  </>;
}
