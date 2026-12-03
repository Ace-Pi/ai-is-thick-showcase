# Motif rendering

The backend validates motif data before rendering. Poster and carousel composition stays in the application's Pillow renderer; Remotion supplies supported motif images and text-label layers.

Install dependencies from the repository root:

```bash
npm --prefix renderer ci
```

From this directory, render a legacy motif with validated input:

```bash
npm run render:still -- out/motif.png --props=/absolute/path/to/motif.json
```

## Vector motifs and labels

The creative vector path validates SVG elements, attributes and local references before rendering. It does not execute model-generated JavaScript or install model-requested dependencies. New backgrounds are text-free; optional structured labels are rendered separately with bounded typography and collision checks. `CreativeStill` accepts `svg`, optional `labels`, `canvasWidth` and `canvasHeight`.

```bash
npm run render:creative -- out/creative.png --props=/absolute/path/to/creative.json
node --test src/label-layout.test.mjs
```

## Optional ComfyUI illustrations

Auto motifs require local ComfyUI at `http://127.0.0.1:8188` (override with `AIT_COMFYUI_BASE_URL`) and the models referenced in `workflows/z_image_turbo.json`:

- `z_image_turbo_bf16.safetensors`
- `qwen_3_4b.safetensors`
- `ae.safetensors`

The workflow generates a 1152 × 512 text-free background. Optional labels are rendered over it. A self-contained SVG embeds the raster image; the illustration is not editable vector geometry. The backend requests model unloading after image jobs.

**Generate motif** requests new artwork. **Update labels only** reuses the saved background, archives a new revision and avoids another ComfyUI image job. Saved previews and exports reuse the selected image.

## Review and archives

The director proposes drawable objects, visible relationships and effects. Concept checks precede image generation. Image review separates observed pixels from interpretation; malformed or unavailable review remains unverified. Bounded repairs and review results are recorded under `data/motif_generations/`, which remains local and ignored by Git.

Set `AIT_CREATIVE_VISION_ENABLED=true` and choose an appropriate local vision model when image review is required. Automated checks do not establish visual quality. Inspect actual artwork for readable labels, correct relationships, unwanted writing, clipping and agreement between preview and export before human approval.
