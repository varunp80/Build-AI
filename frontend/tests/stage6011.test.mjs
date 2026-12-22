import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { toWasteTrendData } from '../src/utils/wasteChart.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcRoot = path.resolve(__dirname, '../src');

test('AtlassianIntegration imports Info icon and uses no undeclared JSX tags', () => {
  const filePath = path.join(srcRoot, 'pages', 'AtlassianIntegration.jsx');
  const code = fs.readFileSync(filePath, 'utf8');

  assert.match(code, /import\s*\{[\s\S]*?\bInfo\b[\s\S]*?\}\s*from\s*['"]lucide-react['"]/);
  assert.match(code, /<Info\s+size=\{18\}\s*\/>/);

  const declared = new Set(['Fragment', 'React']);
  for (const m of code.matchAll(/import\s+(?:([A-Za-z0-9_]+)\s*,?\s*)?(?:\{([^}]+)\})?\s*from/g)) {
    if (m[1]) declared.add(m[1]);
    if (m[2]) {
      m[2].split(',').forEach((s) => {
        const p = s.trim();
        if (!p) return;
        const alias = p.split(/\s+as\s+/);
        declared.add((alias[1] || alias[0]).trim());
      });
    }
  }
  for (const m of code.matchAll(/(?:function|const|let|var|class)\s+([A-Z][A-Za-z0-9_]*)\b/g)) {
    declared.add(m[1]);
  }
  for (const m of code.matchAll(/<([A-Z][A-Za-z0-9_]*)\b/g)) {
    assert.ok(declared.has(m[1]), `Undeclared JSX component <${m[1]}> in AtlassianIntegration.jsx`);
  }
});

test('toWasteTrendData maps /api/v1/waste/analyse records to WasteTrendChart shape', () => {
  assert.deepEqual(toWasteTrendData(), []);
  assert.deepEqual(toWasteTrendData(null), []);

  const mapped = toWasteTrendData([
    { material: 'Cement', planned: 500, variance: 12.34 },
    { material: 'Steel', planned: 2000, variance: -4.56, damaged: 40 },
    { planned: 0, variance: 'bad', damaged: 5 },
  ]);

  assert.deepEqual(mapped, [
    { month: 'Cement', waste: 12.3, damaged: null },
    { month: 'Steel', waste: -4.6, damaged: 2 },
    { month: 'Material', waste: 0, damaged: null },
  ]);

  const capped = toWasteTrendData(
    Array.from({ length: 15 }, (_, idx) => ({ material: `Mat-${idx}`, planned: 100, variance: idx })),
  );
  assert.equal(capped.length, 12);
  assert.equal(capped[0].month, 'Mat-0');
  assert.equal(capped[11].month, 'Mat-11');
});
