import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { ExperienceLibraryItem } from "../types/experienceContent";

export function ExperienceStudioChooserPage() {
  const [items, setItems] = useState<ExperienceLibraryItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    apiRequest<ExperienceLibraryItem[]>("/experiences/library")
      .then(setItems)
      .catch((reason: Error) => setError(reason.message));
  }, []);

  return <section>
    <PageHeader eyebrow="M7.4 · Personal content" title="Experience Studio" description="Choose an account or resume one of its content packages." />
    <ErrorBanner message={error} />
    <div className="mt-8 grid gap-3">
      {items.filter((item) => item.status !== "archived").map((item) => <article key={item.id} className="border border-white/10 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link to={`/experiences/${item.id}/studio`} className="font-display text-xl uppercase hover:text-electric">{item.title}</Link>
          <span className="border border-white/15 px-3 py-1 text-xs uppercase text-paper/65">Experience · {item.status}</span>
        </div>
        <p className="mt-2 text-sm text-paper/60">{item.project || "Personal content"}{item.summary ? ` · ${item.summary}` : ""}</p>
        {item.packages.length > 0 && <div className="mt-4 flex flex-wrap gap-2">{item.packages.map((packageItem) => <Link key={packageItem.id} className="border border-electric/35 px-3 py-2 text-xs uppercase text-electric hover:border-electric" to={`/experiences/${item.id}/studio?package=${packageItem.id}&stage=Package%20Review`}>
          {packageItem.format} · {packageItem.status} · Open #{packageItem.id}
        </Link>)}</div>}
      </article>)}
    </div>
    <Link className="mt-6 inline-block text-electric" to="/experiences">Manage Experience Library →</Link>
  </section>;
}
