const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

// Conservative text bounds, deterministic in preview/export. Semantic placement
// comes from the director; vision review checks association with illustration objects.
export function layoutLabels(labels, canvasWidth, canvasHeight) {
  const margin = 10;
  const placed = [];
  const fontSize = canvasHeight > 300 ? 28 : 20;
  for (const label of labels) {
    const width = Math.min(canvasWidth * .42, Math.max(80, label.text.length * fontSize + 24));
    const lines = Math.ceil(label.text.length * fontSize / (width - 24));
    const height = Math.ceil(lines * fontSize * 1.15 + 12);
    const offset = label.align === 'left' ? 0 : label.align === 'right' ? width : width / 2;
    const preferredX = clamp(label.x * canvasWidth - offset, margin, canvasWidth - width - margin);
    const preferredY = clamp(label.y * canvasHeight - height / 2, margin, canvasHeight - height - margin);
    const candidates = [{x: preferredX, y: preferredY}];
    // Search closest available positions while keeping the preferred anchor first.
    for (let y = margin; y <= canvasHeight - height - margin; y += 8) {
      for (let x = margin; x <= canvasWidth - width - margin; x += 16) candidates.push({x, y});
    }
    candidates.sort((a, b) => Math.hypot(a.x - preferredX, a.y - preferredY) - Math.hypot(b.x - preferredX, b.y - preferredY));
    const position = candidates.find(({x, y}) => placed.every(p => x + width + 6 <= p.x || p.x + p.width + 6 <= x || y + height + 6 <= p.y || p.y + p.height + 6 <= y));
    if (!position) throw new Error('Motif labels cannot fit without collisions; reduce label count or copy.');
    placed.push({label, ...position, width, height, fontSize});
  }
  return placed;
}
