import { FormEvent, useEffect, useState } from "react";

import { apiRequest } from "../api/client";
import { PageHeader } from "../components/PageHeader";
import type { AIProfile, ProviderName, ProviderStatus } from "../types/ai";
import type { BrandSettings, SettingsResponse, StorageSettings } from "../types/settings";

export function SettingsPage() {
  const [brand, setBrand] = useState<BrandSettings | null>(null);
  const [storage, setStorage] = useState<StorageSettings | null>(null);
  const [profiles, setProfiles] = useState<AIProfile[]>([]);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [checkingProviders, setCheckingProviders] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiRequest<SettingsResponse>("/settings"),
      apiRequest<AIProfile[]>("/ai/profiles"),
    ])
      .then(([settingsValue, profileValues]) => {
        setBrand(settingsValue.brand);
        setStorage(settingsValue.storage);
        setProfiles(profileValues);
      })
      .catch((requestError: Error) => setError(requestError.message));
    void refreshProviders();
  }, []);

  async function saveStorage(event: FormEvent) {
    event.preventDefault();
    if (!storage) return;
    setError(null);
    setMessage(null);
    try {
      const saved = await apiRequest<StorageSettings>("/settings/storage", {
        method: "PUT",
        body: JSON.stringify(storage),
      });
      setStorage(saved);
      setMessage("Storage settings saved locally.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Settings could not be saved.");
    }
  }

  async function saveBrand(event: FormEvent) {
    event.preventDefault();
    if (!brand) return;
    setError(null);
    setMessage(null);
    try {
      const saved = await apiRequest<BrandSettings>("/settings/brand", {
        method: "PUT",
        body: JSON.stringify(brand),
      });
      setBrand(saved);
      setMessage("Brand settings saved locally.");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Settings could not be saved.");
    }
  }

  function updateBrand<K extends keyof BrandSettings>(key: K, value: BrandSettings[K]) {
    setBrand((current) => current ? { ...current, [key]: value } : current);
  }

  async function refreshProviders() {
    setCheckingProviders(true);
    setError(null);
    try { setProviders(await apiRequest<ProviderStatus[]>("/ai/providers")); }
    catch (requestError) { setError(requestError instanceof Error ? requestError.message : "Provider health could not be checked."); }
    finally { setCheckingProviders(false); }
  }

  async function saveProfile(profile: AIProfile) {
    setError(null);
    setMessage(null);
    try {
      const saved = await apiRequest<AIProfile>(`/ai/profiles/${profile.task_type}`, {
        method: "PUT",
        body: JSON.stringify({
          provider: profile.provider,
          model: profile.model,
          temperature: profile.temperature,
          token_limit: profile.token_limit,
          timeout_seconds: profile.timeout_seconds,
          max_retries: profile.max_retries,
        }),
      });
      setProfiles((current) => current.map((item) => item.task_type === saved.task_type ? saved : item));
      setMessage(`${profile.task_type.replaceAll("_", " ")} profile saved.`);
    } catch (requestError) { setError(requestError instanceof Error ? requestError.message : "AI profile could not be saved."); }
  }

  return (
    <section>
      <PageHeader
        eyebrow="M3 · Local configuration"
        title="Settings"
        description="Mutable preferences and AI task profiles live in SQLite. API keys always remain environment-only and are never returned here."
      />
      {error && <div role="alert" className="mt-8 border border-red-400/40 bg-red-500/10 p-4">{error}</div>}
      {message && <div role="status" className="mt-8 border border-electric/40 bg-electric/10 p-4">{message}</div>}

      <div className="mt-10 grid gap-6 xl:grid-cols-2">
        <form onSubmit={saveBrand} className="border border-white/10 bg-white/[0.025] p-6">
          <h2 className="font-display text-2xl uppercase">Brand defaults</h2>
          {brand ? (
            <div className="mt-6 space-y-4">
              <TextField label="Series name" value={brand.series_name} onChange={(value) => updateBrand("series_name", value)} />
              <TextField label="Thesis" value={brand.thesis} multiline onChange={(value) => updateBrand("thesis", value)} />
              <TextField label="Tone (one per line)" value={brand.tone.join("\n")} multiline onChange={(value) => updateBrand("tone", splitLines(value))} />
              <TextField label="Avoid (one per line)" value={brand.avoid.join("\n")} multiline onChange={(value) => updateBrand("avoid", splitLines(value))} />
              <TextField label="Must include (one per line)" value={brand.must.join("\n")} multiline onChange={(value) => updateBrand("must", splitLines(value))} />
              <TextField label="Poster sizes (one per line)" value={brand.poster_sizes.join("\n")} multiline onChange={(value) => updateBrand("poster_sizes", splitLines(value))} />
              <fieldset className="border border-white/10 p-4">
                <legend className="px-2 text-xs uppercase tracking-wider text-paper/45">Visual direction</legend>
                <div className="space-y-4">
                  {(Object.keys(brand.visual) as Array<keyof BrandSettings["visual"]>).map((key) => (
                    <TextField
                      key={key}
                      label={key.replaceAll("_", " ")}
                      value={brand.visual[key]}
                      onChange={(value) => setBrand((current) => current ? { ...current, visual: { ...current.visual, [key]: value } } : current)}
                    />
                  ))}
                </div>
              </fieldset>
              <p className="border-l-2 border-electric pl-3 text-sm text-paper/60">
                Safety boundary: human approval is always required and automatic publishing is always off.
              </p>
              <button type="submit" className="bg-acid px-5 py-2.5 text-sm font-bold uppercase tracking-wider text-white">
                Save brand settings
              </button>
            </div>
          ) : (
            <p className="mt-6 text-sm text-paper/55">Run the seed command to load brand defaults.</p>
          )}
        </form>

        <form onSubmit={saveStorage} className="border border-white/10 bg-white/[0.025] p-6">
          <h2 className="font-display text-2xl uppercase">Local storage</h2>
          <label className="mt-6 block text-sm text-paper/65">
            Data path
            <input
              aria-label="Data path"
              value={storage?.data_path ?? ""}
              onChange={(event) => setStorage((current) => current ? { ...current, data_path: event.target.value } : current)}
              className="mt-2 w-full border border-white/15 bg-black/30 px-3 py-2 text-paper outline-none focus:border-electric"
              required
            />
          </label>
          <label className="mt-4 block text-sm text-paper/65">
            Export path
            <input
              aria-label="Export path"
              value={storage?.export_path ?? ""}
              onChange={(event) => setStorage((current) => current ? { ...current, export_path: event.target.value } : current)}
              className="mt-2 w-full border border-white/15 bg-black/30 px-3 py-2 text-paper outline-none focus:border-electric"
              required
            />
          </label>
          <button
            type="submit"
            disabled={!storage}
            className="mt-6 bg-acid px-5 py-2.5 text-sm font-bold uppercase tracking-wider text-white disabled:opacity-40"
          >
            Save storage settings
          </button>
        </form>
      </div>

      <section className="mt-6 border border-white/10 p-6">
        <div className="flex flex-wrap items-center gap-4"><div><h2 className="font-display text-2xl uppercase">AI providers</h2><p className="mt-1 text-sm text-paper/50">Models are discovered automatically. API credentials remain environment-only; restart the backend after changing them.</p></div><button onClick={refreshProviders} disabled={checkingProviders} className="ml-auto border border-electric/50 px-4 py-2 text-xs font-bold uppercase text-electric disabled:opacity-40">{checkingProviders ? "Checking…" : "Refresh models"}</button></div>
        {providers.length > 0 && <div className="mt-5 grid gap-3 md:grid-cols-3">{providers.map((provider) => <div key={provider.name} className="border border-white/10 bg-white/[0.025] p-4"><div className="flex items-center gap-2"><h3 className="font-display uppercase">{providerLabel(provider.name)}</h3><span className={`h-2 w-2 rounded-full ${provider.healthy ? "bg-emerald-400" : "bg-red-400"}`} /><span className="text-xs uppercase text-paper/40">{provider.configured ? "configured" : "not configured"}</span></div><p className="mt-2 text-sm text-paper/50">{provider.detail}</p><p className="mt-2 text-xs text-paper/35">{provider.models.length ? `${provider.models.length} models available` : "No models reported"}</p></div>)}</div>}
        <div className="mt-6 grid gap-4 xl:grid-cols-2">{profiles.map((profile) => <ProfileCard key={profile.task_type} profile={profile} providers={providers} checkingProviders={checkingProviders} onChange={(changed) => setProfiles((current) => current.map((item) => item.task_type === changed.task_type ? changed : item))} onSave={saveProfile} />)}</div>
        {!profiles.length && <p className="mt-5 text-sm text-paper/45">Run the seed command to create the four task profiles.</p>}
      </section>
    </section>
  );
}

function ProfileCard({ profile, providers, checkingProviders, onChange, onSave }: { profile: AIProfile; providers: ProviderStatus[]; checkingProviders: boolean; onChange: (profile: AIProfile) => void; onSave: (profile: AIProfile) => Promise<void> }) {
  function update<K extends keyof AIProfile>(key: K, value: AIProfile[K]) {
    onChange({ ...profile, [key]: value });
  }

  const providerNames = Array.from(new Set([
    ...providers.filter((provider) => provider.configured).map((provider) => provider.name),
    profile.provider,
  ]));
  const providerStatus = providers.find((provider) => provider.name === profile.provider);
  const models = providerStatus?.models ?? [];
  const savedModelUnavailable = Boolean(profile.model && !models.includes(profile.model));
  const modelOptions = savedModelUnavailable ? [profile.model, ...models] : models;

  function changeProvider(provider: ProviderName) {
    const firstModel = providers.find((item) => item.name === provider)?.models[0] ?? "";
    onChange({ ...profile, provider, model: firstModel });
  }

  return (
    <div className="border border-white/10 bg-white/[0.025] p-5">
      <h3 className="font-display text-lg uppercase">{profile.task_type.replaceAll("_", " ")}</h3>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <label className="text-sm text-paper/60">Provider<select aria-label={`${profile.task_type} provider`} className="mt-2 w-full border border-white/15 bg-ink px-3 py-2" value={profile.provider} onChange={(event) => changeProvider(event.target.value as ProviderName)}>{providerNames.map((provider) => <option key={provider} value={provider}>{providerLabel(provider)}{providers.find((item) => item.name === provider)?.configured === false ? " (not configured)" : ""}</option>)}</select></label>
        <label className="text-sm text-paper/60">Model<select aria-label={`${profile.task_type} model`} className="mt-2 w-full border border-white/15 bg-ink px-3 py-2 disabled:opacity-50" value={profile.model} onChange={(event) => update("model", event.target.value)} disabled={checkingProviders || models.length === 0} required>{checkingProviders && <option value={profile.model}>Loading models…</option>}{!checkingProviders && modelOptions.length === 0 && <option value="">No models available</option>}{!checkingProviders && modelOptions.map((model) => <option key={model} value={model}>{model}{savedModelUnavailable && model === profile.model ? " (saved, not currently available)" : ""}</option>)}</select></label>
        <NumberField label="Temperature" value={profile.temperature} min={0} max={2} step={0.1} onChange={(value) => update("temperature", value)} />
        <NumberField label="Token limit" value={profile.token_limit} min={128} max={100000} onChange={(value) => update("token_limit", value)} />
        <NumberField label="Timeout seconds" value={profile.timeout_seconds} min={1} max={600} onChange={(value) => update("timeout_seconds", value)} />
        <NumberField label="Max retries" value={profile.max_retries} min={0} max={5} onChange={(value) => update("max_retries", value)} />
      </div>
      <button onClick={() => onSave(profile)} disabled={!profile.model || checkingProviders} className="mt-4 bg-acid px-4 py-2 text-xs font-bold uppercase disabled:opacity-40">Save profile</button>
    </div>
  );
}

function providerLabel(provider: ProviderName): string {
  if (provider === "openai") return "OpenAI-compatible";
  if (provider === "anthropic") return "Anthropic";
  return "Ollama";
}

function NumberField({ label, value, min, max, step = 1, onChange }: { label: string; value: number; min: number; max: number; step?: number; onChange: (value: number) => void }) {
  return <label className="text-sm text-paper/60">{label}<input type="number" className="mt-2 w-full border border-white/15 bg-ink px-3 py-2" value={value} min={min} max={max} step={step} onChange={(event) => onChange(Number(event.target.value))} /></label>;
}

function splitLines(value: string): string[] {
  return value.split("\n").map((item) => item.trim()).filter(Boolean);
}

function TextField({
  label,
  value,
  multiline = false,
  onChange,
}: {
  label: string;
  value: string;
  multiline?: boolean;
  onChange: (value: string) => void;
}) {
  const className = "mt-2 w-full border border-white/15 bg-black/30 px-3 py-2 text-paper outline-none focus:border-electric";
  return (
    <label className="block text-sm capitalize text-paper/65">
      {label}
      {multiline ? (
        <textarea className={`${className} min-h-24`} value={value} onChange={(event) => onChange(event.target.value)} required />
      ) : (
        <input className={className} value={value} onChange={(event) => onChange(event.target.value)} required />
      )}
    </label>
  );
}
