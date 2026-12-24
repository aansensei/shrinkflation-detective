"use client";

import Link from "next/link";
import { useI18n } from "@/i18n/context";
import { withBasePath } from "@/lib/basePath";

const profiles = [
  { label: "Portfolio", href: "https://aansensei.dev" },
  { label: "LinkedIn", href: "https://www.linkedin.com/in/cao-thien-an-nguyen" },
  { label: "GitHub", href: "https://github.com/aansensei" },
  { label: "Source code", href: "https://github.com/aansensei/shrinkflation-detective" },
];

export function AuthorDossier() {
  const { t, tRich, href } = useI18n();
  return (
    <section id="author" aria-labelledby="author-title" className="author-dossier panel p-4 sm:p-6">
      <h2 id="author-title" className="font-serif text-2xl font-medium">{t("about.author.heading")}</h2>
      <div className="flex items-center gap-4">
        <img className="author-portrait" src={withBasePath("/author-avatar.jpg")} width={112}
          height={112} loading="lazy" alt={t("about.author.photoAlt")} />
        <div className="min-w-0">
          <p className="font-serif text-xl font-semibold">Cao Thien An Nguyen</p>
          <p className="mt-1 text-sm text-[var(--muted)]">{t("about.author.role")}</p>
          <img className="mt-2 h-auto w-11" src={withBasePath("/ncta.png")} width={44} height={23}
            loading="lazy" alt="" />
        </div>
      </div>
      <p className="text-sm leading-6 text-[var(--muted)]">
        {tRich("about.author.bio", {
          highlight1: t("about.author.bioHighlight1"),
          highlight2: t("about.author.bioHighlight2"),
        })}
      </p>
      <div className="panel-tint p-4">
        <p className="num text-2xl font-semibold text-[var(--aqua-deep)]">{t("about.author.factNumber")}</p>
        <p className="mt-1 text-sm">{t("about.author.factText")}</p>
        <Link className="mt-1 inline-flex min-h-[44px] items-center underline underline-offset-4" href={href("/#story")}>
          {t("about.ctaStory")}
        </Link>
      </div>
      <p className="text-sm leading-6 text-[var(--muted)]">
        {t("about.author.siblingText")}{" "}
        <a className="underline underline-offset-4" href="https://aansensei.dev/projects/shadow-rent/">
          {t("about.author.linkSibling")}
        </a>
      </p>
      <ul className="author-links">
        {profiles.map(({ label, href: url }) => (
          <li key={url} className="min-w-0"><a className="btn-flat" href={url}>
            {label === "Portfolio" ? t("about.author.linkPortfolio") : label === "Source code" ? t("about.author.linkSource") : label}
          </a></li>
        ))}
      </ul>
    </section>
  );
}
