// 辞書の網羅性を守る。言語を足したり画面の文言を増やしたときに、
// 訳し忘れとプレースホルダの取り違えをここで止める。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { LANGS, t, setLang, getLang, missingKeys } from '../web/i18n/index.js';
import ja from '../web/i18n/ja.js';

const placeholders = (s) => [...String(s).matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(',');

test('every language has exactly the keys ja has', () => {
  assert.deepEqual(missingKeys(), {});
});

test('every language has a dictionary file and a picker entry', async () => {
  const files = readdirSync(new URL('../web/i18n/', import.meta.url))
    .filter((f) => f.endsWith('.js') && f !== 'index.js')
    .map((f) => f.replace(/\.js$/, ''));
  assert.deepEqual(files.sort(), LANGS.map((l) => l.code).sort());
  for (const { code, name } of LANGS) {
    assert.ok(name.trim(), `${code} needs a display name`);
    assert.ok((await import(`../web/i18n/${code}.js`)).default, `${code}.js must export a dictionary`);
  }
});

test('placeholders match the Japanese source in every language', async () => {
  for (const { code } of LANGS) {
    const d = (await import(`../web/i18n/${code}.js`)).default;
    for (const key of Object.keys(ja)) {
      assert.equal(placeholders(d[key]), placeholders(ja[key]),
        `${code}: placeholders of "${key}" differ from ja`);
    }
  }
});

test('no translation is blank', async () => {
  for (const { code } of LANGS) {
    const d = (await import(`../web/i18n/${code}.js`)).default;
    for (const [key, value] of Object.entries(d)) assert.ok(String(value).trim(), `${code}: "${key}" is blank`);
  }
});

test('t() interpolates and falls back to Japanese, never to a blank', () => {
  const before = getLang();
  setLang('en', { persist: false });
  assert.equal(t('admin.minutes', { n: 7 }), '7 min');
  assert.equal(t('this.key.does.not.exist'), 'this.key.does.not.exist');
  setLang('ja', { persist: false });
  assert.equal(t('dir.arrive'), '避難場所に到着');
  setLang(before, { persist: false });
});

test('every data-i18n key used in index.html exists', () => {
  const html = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const used = [...html.matchAll(/data-i18n(?:-html|-aria-label|-title)?="([^"]+)"/g)].map((m) => m[1]);
  assert.ok(used.length > 15, `expected many data-i18n attributes, found ${used.length}`);
  for (const key of used) assert.ok(key in ja, `index.html uses "${key}" which is missing from ja.js`);
});

test('every t() key used in the UI and core exists in the dictionary', () => {
  const dirs = ['../web/ui/', '../web/core/'];
  let checked = 0;
  for (const dir of dirs) {
    for (const f of readdirSync(new URL(dir, import.meta.url)).filter((x) => x.endsWith('.js'))) {
      const src = readFileSync(new URL(dir + f, import.meta.url), 'utf8');
      // 静的なキーだけを見る。`profile.${id}` のような動的なキーは下のテストで確認する。
      for (const m of src.matchAll(/\bt\('([^']+)'/g)) {
        assert.ok(m[1] in ja, `${f} uses t('${m[1]}') which is missing from ja.js`);
        checked++;
      }
    }
  }
  assert.ok(checked > 40, `expected many t() calls, found ${checked}`);
});

test('keys built from ids at runtime all exist', async () => {
  const { PROFILES, DISASTERS } = await import('../web/core/profiles.js');
  const { REASONS } = await import('../web/core/cost.js');
  const { HAZARD_LAYERS, WATER_DEPTH_CLASSES } = await import('../web/core/flags.js');
  for (const id of Object.keys(PROFILES)) assert.ok(`profile.${id}` in ja, `profile.${id}`);
  for (const id of Object.keys(DISASTERS)) {
    assert.ok(`disaster.${id}` in ja, `disaster.${id}`);
    assert.ok(`disaster.${id}.note` in ja, `disaster.${id}.note`);
  }
  for (const r of REASONS) assert.ok(`reason.${r}` in ja, `reason.${r}`);
  for (const l of HAZARD_LAYERS) assert.ok(`layer.${l}` in ja, `layer.${l}`);
  for (let c = 0; c < WATER_DEPTH_CLASSES; c++) assert.ok(`depth.${c}` in ja, `depth.${c}`);
});

test('core no longer carries display text', async () => {
  for (const f of ['profiles.js', 'cost.js', 'flags.js']) {
    const src = readFileSync(new URL(`../web/core/${f}`, import.meta.url), 'utf8');
    const code = src.replace(/\/\/[^\n]*/g, '').replace(/\/\*[\s\S]*?\*\//g, '');
    assert.ok(!/[\u3040-\u30ff\u4e00-\u9faf]/.test(code),
      `${f} still has Japanese outside comments; display text belongs in web/i18n/`);
  }
});
