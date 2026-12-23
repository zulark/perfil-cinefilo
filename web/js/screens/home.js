import { loadExample } from "../api.js";
import { BRAND } from "../brand.js";
import { INK } from "../canvas/palette.js";
import { FONTS, loadFonts, woodType } from "../canvas/toolkit.js";
import { sceneList } from "../canvas/scenes/index.js";
import { element, paintWall, show } from "../dom.js";
import { otherLocale, stringsOf } from "../i18n/index.js";

const WALL = "#ffc933";
const SHOWN_CARDS = ["conflict", "directors", "cover"];
const CARD_WIDTH = 540;

export function showHome({ locale, username = "", error = "", onSubmit, onExample, onLocale }) {
  const strings = stringsOf(locale);
  paintWall(WALL);
  const input = element("input", {
    id: "username",
    name: "username",
    value: username,
    autocomplete: "username",
    autocapitalize: "none",
    spellcheck: "false",
    maxlength: 60,
    required: true,
  });
  const submit = (event) => {
    event.preventDefault();
    if (input.value.trim()) onSubmit(input.value.trim());
  };
  const name = element(
    "h1",
    { class: "home-name" },
    element("span", { class: "visually-hidden", text: BRAND }),
  );
  const wall = element("button", {
    class: "home-wall",
    type: "button",
    "aria-label": strings.home.example,
    onclick: onExample,
  });
  const other = otherLocale(locale);
  show(
    element(
      "div",
      { class: "home" },
      element(
        "div",
        { class: "home-bar" },
        element("button", {
          class: "link",
          type: "button",
          lang: other,
          text: stringsOf(other).languageName,
          onclick: () => onLocale(other),
        }),
      ),
      element(
        "div",
        { class: "home-copy" },
        name,
        element("p", { class: "home-pitch", text: strings.home.pitch }),
        element("p", { class: "home-error paper paper-dark", role: "alert", text: error }),
        element(
          "form",
          { class: "home-form", onsubmit: submit },
          element(
            "label",
            { class: "home-field paper", for: "username" },
            element("span", { class: "visually-hidden", text: strings.home.field }),
            element("span", { "aria-hidden": "true", text: "letterboxd.com/" }),
            input,
          ),
          element("button", { class: "stamp paper paper-dark", text: strings.home.submit }),
        ),
        element("p", { class: "home-note", text: strings.home.note }),
        element("p", { class: "home-credit", text: strings.home.credit }),
      ),
      wall,
    ),
  );
  if (matchMedia("(hover: hover)").matches) input.focus();
  decorate(name, wall, locale, strings);
}

// Letreiro e cartazes chegam depois do formulário, que já funciona sem eles
async function decorate(name, wall, locale, strings) {
  await loadFonts();
  const letters = woodType(BRAND.toLocaleUpperCase(), FONTS.heavy, 1240, 230, {
    color: INK,
    seed: 11,
    wearAmount: 0.04,
  });
  letters.setAttribute("aria-hidden", "true");
  name.append(letters);
  const profile = await loadExample(locale).catch(() => null);
  if (!profile) return;
  const scenes = sceneList(profile);
  for (const id of SHOWN_CARDS) {
    const stage = await scenes.find((scene) => scene.id === id)?.build(strings);
    if (!stage || !wall.isConnected) continue;
    const canvas = element("canvas", {
      width: CARD_WIDTH,
      height: (CARD_WIDTH * 16) / 9,
      "aria-hidden": "true",
    });
    stage.renderStill(canvas.getContext("2d"));
    wall.append(canvas);
  }
}
