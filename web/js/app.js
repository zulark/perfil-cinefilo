import { AnalysisError, analyze, loadExample } from "./api.js";
import { announce } from "./dom.js";
import { currentLocale, rememberLocale, stringsOf } from "./i18n/index.js";
import { showDeck } from "./screens/deck.js";
import { showHome } from "./screens/home.js";
import { showLoading } from "./screens/loading.js";

let locale = currentLocale();
let running = null;
let deck = null;

const address = () => new URLSearchParams(location.search);

function visit(search) {
  history.pushState(null, "", search || location.pathname);
  route();
}

function stopEverything() {
  running?.abort(new DOMException("", "AbortError"));
  running = null;
  deck?.close();
  deck = null;
}

function route() {
  stopEverything();
  document.documentElement.lang = locale;
  const username = address().get("u");
  if (address().has("example")) openExample();
  else if (username) openProfile(username);
  else openHome();
}

function openHome(details = {}) {
  showHome({
    locale,
    ...details,
    onSubmit: (username) => visit(`?u=${encodeURIComponent(username)}`),
    onExample: () => visit("?example"),
    onLocale: (chosen) => {
      locale = chosen;
      rememberLocale(chosen);
      visit("");
    },
  });
}

async function openExample() {
  try {
    const profile = await loadExample(locale);
    deck = showDeck({ profile: { ...profile, isExample: true }, onLeave: () => visit("") });
  } catch (error) {
    openHome({ error: messageOf(error) });
  }
}

async function openProfile(username) {
  const attempt = new AbortController();
  running = attempt;
  const loading = showLoading({ locale, onCancel: () => visit("") });
  try {
    const profile = await analyze(username, locale, { signal: attempt.signal, onProgress: loading.update });
    loading.stop();
    deck = showDeck({ profile, onLeave: () => visit("") });
  } catch (error) {
    loading.stop();
    if (attempt.signal.aborted) return;
    history.replaceState(null, "", location.pathname);
    openHome({ username, error: messageOf(error) });
    announce(messageOf(error));
  }
}

function messageOf(error) {
  const { errors } = stringsOf(locale);
  if (!(error instanceof AnalysisError)) console.error(error);
  return error.message && error instanceof AnalysisError
    ? error.message
    : (errors[error.code] ?? errors.unexpected);
}

addEventListener("popstate", route);
route();
