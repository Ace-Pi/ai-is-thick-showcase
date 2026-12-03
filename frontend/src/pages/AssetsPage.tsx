import { useEffect, useMemo, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import { apiRequest } from "../api/client";
import { ErrorBanner, inputClass } from "../components/FormControls";
import { PageHeader } from "../components/PageHeader";
import type { Asset } from "../types/visual";

export function AssetsPage() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [category, setCategory] = useState("all");
  const [showUnapproved, setShowUnapproved] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | "uploading" | null>(null);
  const [uploadFiles, setUploadFiles] = useState<File[]>([]);
  const [uploadName, setUploadName] = useState("");
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadCategory, setUploadCategory] = useState("core");
  const [uploadTags, setUploadTags] = useState("");
  const [editingAssetId, setEditingAssetId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [editTags, setEditTags] = useState("");
  const [editMetadata, setEditMetadata] = useState("{}");

  useEffect(() => {
    apiRequest<Asset[]>("/assets?type=robot")
      .then(setAssets)
      .catch((requestError: Error) => setError(requestError.message));
  }, []);

  const categories = useMemo(() => ["all", ...new Set(assets.map((asset) => asset.category))], [assets]);
  const visible = assets.filter((asset) => (category === "all" || asset.category === category) && (showUnapproved || asset.approved));

  function addUploadFiles(event: ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(event.target.files ?? []);
    setUploadFiles((current) => {
      const existing = new Set(current.map((file) => `${file.name}:${file.size}:${file.lastModified}`));
      return [...current, ...selected.filter((file) => !existing.has(`${file.name}:${file.size}:${file.lastModified}`))];
    });
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    if (!uploadFiles.length) {
      setError("Choose a folder or one or more images before uploading.");
      return;
    }
    setBusy("uploading");
    setUploadProgress(0);
    setError(null);
    const created: Asset[] = [];
    const failures: string[] = [];
    try {
      for (const [index, file] of uploadFiles.entries()) {
        const form = new FormData();
        form.append("file", file);
        const fileStem = file.name.replace(/\.[^.]+$/, "");
        form.append("name", uploadFiles.length === 1 && uploadName.trim() ? uploadName.trim() : fileStem);
        form.append("type", "robot");
        form.append("category", uploadCategory.trim() || "manual");
        form.append("tags", uploadTags);
        form.append("metadata_json", "{}");
        try {
          const response = await fetch("/api/v1/assets/upload", { method: "POST", body: form });
          if (!response.ok) {
            let detail = `Upload failed (${response.status})`;
            try {
              const problem = (await response.json()) as { detail?: string; title?: string };
              detail = problem.detail ?? problem.title ?? detail;
            } catch {
              // Keep the useful status fallback when the server response is not JSON.
            }
            throw new Error(detail);
          }
          created.push((await response.json()) as Asset);
        } catch (requestError) {
          failures.push(`${file.name}: ${requestError instanceof Error ? requestError.message : "upload failed"}`);
        }
        setUploadProgress(index + 1);
      }
      setAssets((current) => [...current, ...created]);
      setUploadFiles([]);
      setUploadName("");
      setUploadTags("");
      formElement.reset();
      if (failures.length) {
        setError(`${created.length} uploaded. ${failures.join("; ")}`);
      }
    } finally {
      setBusy(null);
      setUploadProgress(0);
    }
  }

  function beginEdit(asset: Asset) {
    setEditingAssetId(asset.id);
    setEditName(asset.name);
    setEditCategory(asset.category);
    setEditTags(asset.tags.join(", "));
    setEditMetadata(JSON.stringify(asset.metadata_json, null, 2));
    setError(null);
  }

  async function saveEdit(asset: Asset) {
    setBusy(asset.id);
    setError(null);
    try {
      let metadata: Record<string, unknown>;
      try {
        metadata = JSON.parse(editMetadata) as Record<string, unknown>;
      } catch {
        throw new Error("Composition metadata must be valid JSON.");
      }
      const updated = await apiRequest<Asset>(`/assets/${asset.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim() || asset.name,
          category: editCategory.trim() || "manual",
          tags: editTags.split(",").map((tag) => tag.trim()).filter(Boolean),
          metadata_json: metadata,
        }),
      });
      setAssets((current) => current.map((item) => item.id === updated.id ? updated : item));
      setEditingAssetId(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Asset update failed.");
    } finally {
      setBusy(null);
    }
  }

  async function deleteAsset(asset: Asset) {
    if (!window.confirm(`Delete ${asset.name}? This removes the asset from the library.`)) return;
    setBusy(asset.id);
    setError(null);
    try {
      await apiRequest<void>(`/assets/${asset.id}`, { method: "DELETE" });
      setAssets((current) => current.filter((item) => item.id !== asset.id));
      if (editingAssetId === asset.id) setEditingAssetId(null);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Asset deletion failed.");
    } finally {
      setBusy(null);
    }
  }

  async function approve(asset: Asset) {
    setBusy(asset.id);
    setError(null);
    try {
      const updated = await apiRequest<Asset>(`/assets/${asset.id}/approve`, { method: "POST" });
      setAssets((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Asset approval failed.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section>
      <PageHeader eyebrow="M5 · Asset Library" title="Keep the robot reusable." description="Browse robot metadata by category and approve assets before they can enter a visual composition." />
      <ErrorBanner message={error} />
      <form onSubmit={upload} className="mt-8 border border-electric/25 bg-electric/5 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div><p className="text-xs uppercase tracking-widest text-electric">Add robot asset</p><p className="mt-2 max-w-2xl text-sm leading-6 text-paper/55">Upload a PNG, JPEG, or WebP. New assets start pending so you can review them before Visual Studio can use them.</p></div>
          <button type="submit" className="bg-electric px-4 py-2 text-xs font-bold uppercase text-ink disabled:opacity-40" disabled={busy === "uploading"}>{busy === "uploading" ? `Uploading ${uploadProgress}/${uploadFiles.length}…` : "Upload assets"}</button>
        </div>
        <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <div className="text-xs uppercase tracking-widest text-paper/50"><span>Choose images</span><div className="mt-2 space-y-2"><label className="block normal-case tracking-normal text-paper/65">Select a folder<input aria-label="Robot image folder" type="file" accept="image/png,image/jpeg,image/webp" multiple {...({ webkitdirectory: "", directory: "" } as Record<string, string>)} className="mt-1 block w-full text-sm text-paper/70 file:mr-3 file:border-0 file:bg-white/10 file:px-3 file:py-2 file:text-xs file:uppercase file:text-paper" onChange={addUploadFiles} /></label><label className="block normal-case tracking-normal text-paper/65">Or select image files<input aria-label="Robot image files" type="file" accept="image/png,image/jpeg,image/webp" multiple className="mt-1 block w-full text-sm text-paper/70 file:mr-3 file:border-0 file:bg-white/10 file:px-3 file:py-2 file:text-xs file:uppercase file:text-paper" onChange={addUploadFiles} /></label></div>{uploadFiles.length > 0 && <span className="mt-2 block normal-case tracking-normal text-paper/45">{uploadFiles.length} image{uploadFiles.length === 1 ? "" : "s"} selected</span>}</div>
          <label className="text-xs uppercase tracking-widest text-paper/50">Name (single image)<input aria-label="Asset name" className={`${inputClass} mt-2`} value={uploadName} onChange={(event) => setUploadName(event.target.value)} placeholder="Uses filename for folders" /></label>
          <label className="text-xs uppercase tracking-widest text-paper/50">Category<input aria-label="Asset category" className={`${inputClass} mt-2`} value={uploadCategory} onChange={(event) => setUploadCategory(event.target.value)} placeholder="core or reactions" /></label>
          <label className="text-xs uppercase tracking-widest text-paper/50">Tags<input aria-label="Asset tags" className={`${inputClass} mt-2`} value={uploadTags} onChange={(event) => setUploadTags(event.target.value)} placeholder="happy, celebration" /></label>
        </div>
      </form>
      <div className="mt-8 flex flex-wrap items-center gap-3 border border-white/10 bg-white/[0.02] p-4"><label className="text-xs uppercase tracking-widest text-paper/45" htmlFor="asset-category">Category</label><select id="asset-category" className={`${inputClass} max-w-xs`} value={category} onChange={(event) => setCategory(event.target.value)}>{categories.map((item) => <option key={item} value={item}>{item}</option>)}</select><label className="ml-auto flex items-center gap-2 text-sm text-paper/60"><input type="checkbox" checked={showUnapproved} onChange={(event) => setShowUnapproved(event.target.checked)} /> Show pending</label></div>
      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">{visible.map((asset) => <article key={asset.id} className="border border-white/10 bg-white/[0.02] p-5"><div className="flex items-start justify-between gap-3"><div><p className="font-display text-xl uppercase">{asset.name}</p><p className="mt-1 text-xs uppercase tracking-widest text-electric">{asset.category}</p></div><span className={`text-xs uppercase ${asset.approved ? "text-acid" : "text-paper/35"}`}>{asset.approved ? "approved" : "pending"}</span></div>{editingAssetId === asset.id ? <div className="mt-4 space-y-3"><label className="block text-xs uppercase tracking-widest text-paper/45">Name<input aria-label={`Edit name for ${asset.name}`} className={`${inputClass} mt-2`} value={editName} onChange={(event) => setEditName(event.target.value)} /></label><label className="block text-xs uppercase tracking-widest text-paper/45">Category<input aria-label={`Edit category for ${asset.name}`} className={`${inputClass} mt-2`} value={editCategory} onChange={(event) => setEditCategory(event.target.value)} /></label><label className="block text-xs uppercase tracking-widest text-paper/45">Tags<input aria-label={`Edit tags for ${asset.name}`} className={`${inputClass} mt-2`} value={editTags} onChange={(event) => setEditTags(event.target.value)} /></label><label className="block text-xs uppercase tracking-widest text-paper/45">Composition metadata (JSON)<textarea aria-label={`Edit metadata for ${asset.name}`} className={`${inputClass} mt-2 min-h-32 font-mono text-xs`} value={editMetadata} onChange={(event) => setEditMetadata(event.target.value)} /></label><div className="flex flex-wrap gap-2"><button type="button" className="bg-acid px-3 py-2 text-xs font-bold uppercase text-white disabled:opacity-40" disabled={busy === asset.id} onClick={() => void saveEdit(asset)}>Save changes</button><button type="button" className="border border-white/15 px-3 py-2 text-xs uppercase text-paper/60" disabled={busy === asset.id} onClick={() => setEditingAssetId(null)}>Cancel</button></div></div> : <><p className="mt-4 text-sm leading-6 text-paper/55">{asset.tags.join(" · ") || "No tags yet"}</p><p className="mt-2 text-xs leading-5 text-paper/35">{[asset.metadata_json.pose, asset.metadata_json.preferred_side, ...(Array.isArray(asset.metadata_json.interaction_roles) ? asset.metadata_json.interaction_roles : [])].filter(Boolean).join(" · ") || "No composition hints yet"}</p><p className="mt-3 break-all text-xs text-paper/30">{asset.file_path ?? "Metadata only · placeholder renderer"}</p><div className="mt-5 flex flex-wrap gap-2"><button type="button" className="border border-white/20 px-3 py-2 text-xs uppercase text-paper/70 hover:border-electric/60 hover:text-electric" onClick={() => beginEdit(asset)}>Edit metadata</button>{!asset.approved && <button type="button" className="border border-electric/60 px-3 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40" disabled={busy === asset.id} onClick={() => void approve(asset)}>{busy === asset.id ? "Approving…" : "Approve asset"}</button>}<button type="button" className="border border-red-400/50 px-3 py-2 text-xs uppercase text-red-200 hover:bg-red-500/10 disabled:opacity-40" disabled={busy === asset.id} onClick={() => void deleteAsset(asset)}>Delete</button></div></>}</article>)}</div>{!visible.length && <p className="mt-8 border border-dashed border-white/10 p-6 text-sm text-paper/45">No robot assets match this filter.</p>}
    </section>
  );
}
