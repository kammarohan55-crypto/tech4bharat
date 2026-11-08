import { useCallback, useEffect, useState } from "react";
import { strings, type Lang, type StringKey } from "./strings";

const STORAGE_KEY = "maaru.lang";

export function useLang() {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem(STORAGE_KEY) === "en" ? "en" : "kn"));

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, lang);
    document.documentElement.lang = lang;
  }, [lang]);

  const t = useCallback((key: StringKey) => strings[lang][key], [lang]);
  const toggle = useCallback(() => setLang((l) => (l === "kn" ? "en" : "kn")), []);
  return { lang, t, toggle };
}

export type T = (key: StringKey) => string;
