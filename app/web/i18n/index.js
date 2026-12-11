// 多言語対応。日本語・英語・中国語（簡体字）・韓国語・タイ語。
//
// 辞書は ES モジュールとして静的に読み込む（1言語あたり数KB）。fetch を使わないので、
// Service Worker のプリキャッシュ対象に入れるだけでオフラインでも言語切替が効く。
//
// DOMには触らない純粋なモジュールなので、core からも読み込める（避難経路の読み上げ文など）。
// 画面の静的な文字列は index.html の data-i18n 属性で指定し、applyStatic() が流し込む。
//
// 避難場所の名称と住所は国土地理院のデータそのままで、固有名詞なので翻訳しない。
import ja from './ja.js';
import en from './en.js';
import zh from './zh.js';
import ko from './ko.js';
import th from './th.js';

const DICTS = { ja, en, zh, ko, th };

/** 言語の選択肢。name はその言語の話者が読める表記にする。 */
export const LANGS = Object.freeze([
  { code: 'ja', name: '日本語' },
  { code: 'en', name: 'English' },
  { code: 'zh', name: '简体中文' },
  { code: 'ko', name: '한국어' },
  { code: 'th', name: 'ไทย' },
]);

const FALLBACK = 'ja';
const STORE_KEY = 'evac-lang';
let lang = FALLBACK;

/** `?lang=` → 前回の選択 → ブラウザの言語 → 日本語。 */
export function detectLang() {
  const q = new URLSearchParams(location.search).get('lang');
  if (DICTS[q]) return q;
  try {
    const saved = localStorage.getItem(STORE_KEY);
    if (DICTS[saved]) return saved;
  } catch { /* プライベートモード等で localStorage が使えない場合は無視 */ }
  for (const tag of navigator.languages || [navigator.language || '']) {
    const code = String(tag).toLowerCase();
    if (code.startsWith('ja')) return 'ja';
    if (code.startsWith('zh')) return 'zh';
    if (code.startsWith('ko')) return 'ko';
    if (code.startsWith('th')) return 'th';
    if (code.startsWith('en')) return 'en';
  }
  return FALLBACK;
}

export function getLang() { return lang; }

/** 言語を設定し、<html lang> も合わせる。保存もする。 */
export function setLang(code, { persist = true } = {}) {
  lang = DICTS[code] ? code : FALLBACK;
  if (typeof document !== 'undefined') document.documentElement.lang = lang;
  if (persist) {
    try { localStorage.setItem(STORE_KEY, lang); } catch { /* 保存できなくても動作は続ける */ }
  }
  return lang;
}

/**
 * 翻訳して `{name}` を params で置き換える。
 * 未訳のキーは日本語に、それも無ければキー自体を返す（画面が空白にならないように）。
 */
export function t(key, params) {
  const s = DICTS[lang]?.[key] ?? DICTS[FALLBACK][key] ?? key;
  return params ? s.replace(/\{(\w+)\}/g, (m, k) => (params[k] !== undefined ? String(params[k]) : m)) : s;
}

/**
 * data-i18n 属性を持つ要素に訳文を流し込む。
 *   data-i18n="key"            textContent に入れる
 *   data-i18n-html="key"       innerHTML に入れる（辞書に <b> などを含む場合）
 *   data-i18n-aria-label="key" aria-label に入れる
 *   data-i18n-title="key"      title に入れる
 */
export function applyStatic(root = document) {
  for (const el of root.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
  for (const el of root.querySelectorAll('[data-i18n-html]')) el.innerHTML = t(el.dataset.i18nHtml);
  for (const el of root.querySelectorAll('[data-i18n-aria-label]')) el.setAttribute('aria-label', t(el.dataset.i18nAriaLabel));
  for (const el of root.querySelectorAll('[data-i18n-title]')) el.setAttribute('title', t(el.dataset.i18nTitle));
  if (root === document) document.title = t('app.title');
}

/** 辞書の網羅状況（テストと開発用）。 */
export function missingKeys() {
  const base = Object.keys(ja);
  const out = {};
  for (const [code, d] of Object.entries(DICTS)) {
    const missing = base.filter((k) => !(k in d));
    const extra = Object.keys(d).filter((k) => !(k in ja));
    if (missing.length || extra.length) out[code] = { missing, extra };
  }
  return out;
}
