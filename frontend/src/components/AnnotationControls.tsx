import type { AnnotationLayout } from "../types/visual";
import { inputClass } from "./FormControls";

export function AnnotationControls({
  index,
  value,
  disabled,
  onChange,
  annotationName,
  surfaceLabel = "poster",
  initialValue,
  maxX = 90,
  maxY = 95,
  maxWidth = 100,
  minFontSize = 20,
  maxFontSize = 80,
  resetLabel = "Reset to template position",
  automaticLabel = "Using the template’s annotation position.",
}: {
  index: number;
  value?: AnnotationLayout | null;
  disabled: boolean;
  onChange: (layout: AnnotationLayout | null) => void;
  annotationName?: string;
  surfaceLabel?: string;
  initialValue?: AnnotationLayout;
  maxX?: number;
  maxY?: number;
  maxWidth?: number;
  minFontSize?: number;
  maxFontSize?: number;
  resetLabel?: string;
  automaticLabel?: string;
}) {
  const label = annotationName ?? `Annotation ${index + 1}`;
  const fields = [
    ["x", "Horizontal position", 0, maxX, "%"],
    ["y", "Vertical position", 0, maxY, "%"],
    ["width", "Text width", 10, maxWidth, "%"],
    ["font_size", "Text size", minFontSize, maxFontSize, "px"],
  ] as const;
  return <fieldset disabled={disabled} className="mt-3 space-y-3 border border-white/10 p-3">
    <legend className="px-1 text-xs text-paper/60">{label} placement</legend>
    <label className="flex items-center gap-2 text-xs text-paper/80">
      <input type="checkbox" aria-label={`Place ${label.toLowerCase()} manually`} checked={Boolean(value)} onChange={event => onChange(event.target.checked ? (initialValue ?? { x: index === 0 ? 10 : 50, y: 60, width: 42, font_size: 42 }) : null)} />
      Place manually
    </label>
    {value ? <>
      <p className="text-xs leading-5 text-paper/45">Position is measured from the {surfaceLabel}’s left and top edges. Save and preview to see changes.</p>
      {fields.map(([key, name, min, max, unit]) => <div key={key} className="block text-xs text-paper/65">
        <span className="mb-1 flex items-center justify-between gap-3"><span>{name}</span><span>{value[key]}{unit}</span></span>
        <div className="flex items-center gap-3">
          <input aria-label={`${label} ${name.toLowerCase()}`} type="range" min={min} max={max} step={1} className="min-w-0 flex-1 accent-pink-500" value={value[key]} onChange={event => onChange({ ...value, [key]: Number(event.target.value) })} />
          <input aria-label={`${label} ${name.toLowerCase()} value`} type="number" min={min} max={max} step={1} className={inputClass.replace("w-full", "w-20")} value={value[key]} onChange={event => { if (event.target.value !== "") onChange({ ...value, [key]: Math.max(min, Math.min(max, Number(event.target.value))) }); }} />
        </div>
      </div>)}
      <button type="button" className="text-xs text-electric underline" onClick={() => onChange(null)}>{resetLabel}</button>
    </> : <p className="text-xs text-paper/45">{automaticLabel}</p>}
  </fieldset>;
}
