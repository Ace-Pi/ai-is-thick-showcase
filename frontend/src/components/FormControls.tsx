import type { ReactNode } from "react";

export const inputClass =
  "mt-2 w-full border border-white/15 bg-black/30 px-3 py-2 text-paper outline-none focus:border-electric";

export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="block text-sm text-paper/65">
      {label}
      {children}
    </label>
  );
}

export function ErrorBanner({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div role="alert" className="mt-6 border border-red-400/40 bg-red-500/10 p-4 text-red-100">
      {message}
    </div>
  );
}
