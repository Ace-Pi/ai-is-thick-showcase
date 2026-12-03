import test from 'node:test';
import assert from 'node:assert/strict';
import {layoutLabels} from './label-layout.mjs';

test('optional labels create no layer', () => assert.deepEqual(layoutLabels([], 1152, 512), []));
for (const [width, height] of [[1152, 512], [960, 206]]) {
  test(`edge anchors and crowded labels fit without collisions at ${width}x${height}`, () => {
    const labels = ['Guidance', 'Failed attempts', 'Useful tools'].map((text, i) => ({id: `${i}`, text, x: 1, y: 1, align: 'left'}));
    const placed = layoutLabels(labels, width, height);
    assert.equal(placed.length, 3);
    for (const p of placed) {
      assert.ok(p.x >= 10 && p.y >= 10 && p.x + p.width <= width - 10 && p.y + p.height <= height - 10);
      for (const q of placed) if (p !== q) assert.ok(p.x + p.width <= q.x || q.x + q.width <= p.x || p.y + p.height <= q.y || q.y + q.height <= p.y);
    }
    assert.deepEqual(layoutLabels(labels, width, height), placed);
  });
}
