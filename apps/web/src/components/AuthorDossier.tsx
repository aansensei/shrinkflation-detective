import Link from "next/link";
import { withBasePath } from "@/lib/basePath";

const profiles = [
  { label: "Portfolio", href: "https://aansensei.dev" },
  { label: "LinkedIn", href: "https://www.linkedin.com/in/cao-thien-an-nguyen" },
  { label: "GitHub", href: "https://github.com/aansensei" },
  { label: "Source code", href: "https://github.com/aansensei/shrinkflation-detective" },
];

export function AuthorDossier() {
  return (
    <section id="author" aria-labelledby="author-title" className="author-dossier panel p-4 sm:p-6">
      <h2 id="author-title" className="font-serif text-2xl font-medium">Author</h2>
      <div className="flex items-center gap-4">
        <img className="author-portrait" src={withBasePath("/author.jpg")} width={112}
          height={112} loading="lazy" alt="Portrait of Cao Thien An Nguyen" />
        <div className="min-w-0">
          <p className="font-serif text-xl font-semibold">Cao Thien An Nguyen</p>
          <p className="mt-1 text-sm text-[var(--muted)]">Data Science and Economics, University of Wisconsin-Madison</p>
          <img className="mt-2 h-auto w-11" src={withBasePath("/ncta.png")} width={44} height={23}
            loading="lazy" alt="" />
        </div>
      </div>
      <p className="text-sm leading-6 text-[var(--muted)]">
        I&apos;m from Ho Chi Minh City, Vietnam. I bring economics and data science together to
        explain how prices change, and I check when a number was first published before relying on it.
      </p>
      <div className="panel-tint p-4">
        <p className="num text-2xl font-semibold text-[var(--aqua-deep)]">52 plates</p>
        <p className="mt-1 text-sm">One plate of mì xào giòn a week in 2025.</p>
        <Link className="mt-1 inline-flex min-h-[44px] items-center underline underline-offset-4" href="/#story">
          Read the opening story
        </Link>
      </div>
      <ul className="flex flex-wrap gap-2">
        {profiles.map(({ label, href }) => <li key={href}><a className="btn-flat" href={href}>{label}</a></li>)}
      </ul>
    </section>
  );
}
