// 端末の設定で localStorage に触ると例外になる場合（Cookie・サイトデータのブロック、
// 一部のアプリ内ブラウザなど）でも、アプリが起動してデータを読み込めることを確かめる。
// 以前は evacuee.js の最上位で localStorage を読んでいたため、モジュール全体が読み込めず
// 画面が「データを読み込んでいます」のまま止まった。 Run: npm run test:ui
import { JSDOM } from 'jsdom';
import { readFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const web = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const html = readFileSync(path.join(web, 'index.html'), 'utf8').replace(/<script[\s\S]*?<\/script>/g, '');
const { window } = new JSDOM(html, { url: 'http://localhost/?demo=1&lang=ja', pretendToBeVisual: true });
const blocked = () => { throw new window.DOMException('The operation is insecure.', 'SecurityError'); };
Object.defineProperty(window, 'localStorage', { get: blocked });
Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: blocked });
const layerish = () => ({ addTo() { return this; }, bindTooltip() { return this; }, clearLayers() {} });
window.L = { map: () => ({ on() {}, setView() {}, fitBounds() {}, invalidateSize() {} }), tileLayer: layerish, layerGroup: layerish };
window.fetch = async (u) => {
  const buf = readFileSync(path.join(web, String(u).split('?')[0]));
  return { ok: true, status: 200, json: async () => JSON.parse(buf.toString('utf8')),
    arrayBuffer: async () => buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength) };
};
window.scrollTo = () => {};
for (const k of ['window', 'document', 'location', 'history', 'navigator', 'L', 'fetch', 'Option']) {
  try { globalThis[k] = window[k]; } catch { /* read-only in node */ }
}

await import(pathToFileURL(path.join(web, 'ui', 'app.js')).href);
await new Promise((r) => setTimeout(r, 300));
const status = window.document.getElementById('data-status').textContent;
if (!status.includes('準備完了')) { console.error('FAIL data not ready with storage blocked:', status); process.exit(1); }
window.document.querySelector('#disaster-choices [data-key="flood"]').click(); // 保存できなくても選べる
console.log('storage-blocked OK:', status);
