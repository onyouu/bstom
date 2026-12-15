/** Interface language. Chosen once per browser (stored), else read from the browser; switching reloads the
 *  page so every label, including module-level data like the friend roster, is read again in the new language. */
export type Lang = 'ko' | 'en';
export const LANG_KEY = 'bstom.lang';
export const LANGS: { id: Lang; name: string }[] = [{ id: 'ko', name: '한국어' }, { id: 'en', name: 'English' }];

function detect(): Lang {
  try {
    const saved = globalThis.localStorage?.getItem(LANG_KEY);
    if (saved === 'ko' || saved === 'en') return saved;
  } catch { /* storage blocked: fall back to the browser */ }
  const nav = (globalThis.navigator?.language || 'ko').toLowerCase();
  return nav.startsWith('ko') || !globalThis.document ? 'ko' : 'en';
}

export const lang: Lang = detect();
if (globalThis.document) {
  document.documentElement.lang = lang;
  if (lang === 'en') document.title = 'BSTOM · A round table where ideas grow';
}

/** The label in the current language. Korean stays first so the source reads as before. */
export const tr = (ko: string, en: string) => (lang === 'en' ? en : ko);

export function setLang(next: Lang) {
  if (next === lang) return;
  try { localStorage.setItem(LANG_KEY, next); } catch { /* the reload below still shows the choice once */ }
  location.reload();
}
