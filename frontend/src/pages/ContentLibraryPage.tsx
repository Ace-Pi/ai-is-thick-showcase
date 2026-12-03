import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest } from "../api/client";
import { ErrorBanner, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { ContentPackage } from "../types/content";

export function ContentLibraryPage() {
  const [status, setStatus] = useState("");
  const [packages, setPackages] = useState<ContentPackage[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { const query = status ? `?status=${status}` : ""; void apiRequest<ContentPackage[]>(`/content/packages${query}`).then(setPackages).catch((reason: Error) => setError(reason.message)); }, [status]);
  return <section><PageHeader eyebrow="M6 · Content Library" title="Every package, traceable." description="Browse the packages you have drafted, approved, made Ready, and manually published." /><ErrorBanner message={error} /><div className="mt-8 flex items-center gap-3"><label className="text-xs uppercase tracking-widest text-paper/50">Status</label><select className={`${inputClass} max-w-xs`} value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All packages</option><option value="drafting">Drafting</option><option value="approved">Approved</option><option value="ready">Ready</option><option value="published">Published</option></select></div><div className="mt-6 overflow-hidden border border-white/10"><table className="w-full text-left text-sm"><thead className="bg-white/[0.04] text-xs uppercase tracking-widest text-paper/45"><tr><th className="p-4">Lesson</th><th className="p-4">Series</th><th className="p-4">Status</th><th className="p-4">Publications</th><th className="p-4" /></tr></thead><tbody>{packages.map((item) => <tr key={item.id} className="border-t border-white/10"><td className="p-4 text-paper">{item.lesson.title}</td><td className="p-4 text-paper/55">{item.series_item ? `${item.series_item.series_name} · #${item.series_item.position}` : "Standalone"}</td><td className="p-4 uppercase text-electric">{item.status}</td><td className="p-4 text-paper/55">{item.publication_platforms.length ? item.publication_platforms.join(", ") : "—"}</td><td className="p-4 text-right"><Link className="text-electric hover:text-white" to={`/final-package?package=${item.id}`}>Open →</Link></td></tr>)}</tbody></table>{!packages.length && <p className="p-6 text-sm text-paper/45">No packages match this filter.</p>}</div></section>;
}
