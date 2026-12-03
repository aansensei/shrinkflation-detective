import { Icon, type IconName } from "@/components/Icon";

type StackGroup = {
  title: string;
  label: string;
  icon: IconName;
  items: [string, string][];
};

const groups: Record<"en" | "vi", StackGroup[]> = {
  en: [
    { title: "Data", label: "COLLECTION", icon: "code", items: [["Python", "pipeline"], ["httpx", "requests"], ["DuckDB", "reference data"], ["FastAPI", "API"]] },
    { title: "Website", label: "INTERFACE", icon: "globe", items: [["Next.js", "framework"], ["React", "interface"], ["TypeScript", "types"], ["Tailwind CSS", "styles"], ["Apache ECharts", "charts"]] },
    { title: "Checks", label: "QUALITY", icon: "check", items: [["pytest", "Python tests"], ["Hypothesis", "property tests"], ["ruff", "lint"], ["mypy", "types"], ["TypeScript", "typecheck"]] },
    { title: "Delivery", label: "HOSTING", icon: "externalLink", items: [["GitHub Actions", "CI and collection"], ["GitHub Pages", "static preview"], ["Docker", "local services"]] },
  ],
  vi: [
    { title: "Dữ liệu", label: "THU THẬP", icon: "code", items: [["Python", "xử lý"], ["httpx", "kết nối"], ["DuckDB", "dữ liệu tham chiếu"], ["FastAPI", "API"]] },
    { title: "Website", label: "GIAO DIỆN", icon: "globe", items: [["Next.js", "nền tảng"], ["React", "giao diện"], ["TypeScript", "kiểu dữ liệu"], ["Tailwind CSS", "giao diện"], ["Apache ECharts", "biểu đồ"]] },
    { title: "Kiểm tra", label: "CHẤT LƯỢNG", icon: "check", items: [["pytest", "kiểm thử Python"], ["Hypothesis", "kiểm thử thuộc tính"], ["ruff", "kiểm tra mã"], ["mypy", "kiểm tra kiểu"], ["TypeScript", "kiểm tra kiểu"]] },
    { title: "Triển khai", label: "LƯU TRỮ", icon: "externalLink", items: [["GitHub Actions", "CI và thu thập"], ["GitHub Pages", "bản xem trước"], ["Docker", "dịch vụ cục bộ"]] },
  ],
};

export function BuiltWith({ locale }: { locale: "en" | "vi" }) {
  return (
    <section aria-labelledby="built-with" className="space-y-4">
      <h2 id="built-with" className="font-serif text-2xl font-medium text-[var(--ink)]">
        {locale === "vi" ? "Công nghệ sử dụng" : "Built with"}
      </h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {groups[locale].map((group) => (
          <div key={group.title} className="panel overflow-hidden bg-[var(--surface-2)]">
            <div className="flex items-center gap-3 border-b border-[var(--hairline)] px-4 py-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded bg-[var(--surface)] text-[var(--aqua-deep)]"><Icon name={group.icon} size={16} /></span>
              <h3 className="min-w-0 flex-1 text-sm font-semibold text-[var(--ink)]">{group.title}</h3>
              <span className="num text-right text-[10px] tracking-wider text-[var(--muted)]">{group.label}</span>
            </div>
            <ul className="px-4 py-2">
              {group.items.map(([name, detail]) => (
                <li key={name} className="flex min-h-[36px] items-center justify-between gap-3 border-b border-dashed border-[var(--hairline)] py-1.5 text-sm last:border-0">
                  <span className="min-w-0 text-[var(--ink)]">{name}</span>
                  <span className="rounded-full bg-[var(--surface)] px-2 py-0.5 text-right text-[11px] leading-4 text-[var(--aqua-deep)]">{detail}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
