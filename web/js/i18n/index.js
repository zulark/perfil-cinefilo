import english from "./en.js";
import portuguese from "./pt-BR.js";

const LANGUAGES = { "pt-BR": portuguese, en: english };
const STORAGE_KEY = "lettergraph.locale";

export function currentLocale() {
  const chosen = new URLSearchParams(location.search).get("lang") ?? readStored();
  if (chosen in LANGUAGES) return chosen;
  return navigator.language?.toLowerCase().startsWith("pt") ? "pt-BR" : "en";
}

export const stringsOf = (locale) => LANGUAGES[locale];
export const otherLocale = (locale) => (locale === "en" ? "pt-BR" : "en");

export function rememberLocale(locale) {
  // Navegação privada pode recusar o armazenamento; a escolha vale só para esta visita
  try {
    localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    return;
  }
}

function readStored() {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}
