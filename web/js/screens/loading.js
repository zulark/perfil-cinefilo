import { TEMPERAMENT_INKS, contrastingInk } from "../canvas/palette.js";
import { drawHost } from "../canvas/symbols.js";
import { announce, element, paintWall, prefersStillness, show } from "../dom.js";
import { stringsOf } from "../i18n/index.js";

const SYMBOL_SECONDS = 1.5;
const FRAME_MILLISECONDS = 1000 / 12;
const HINT_AFTER = 9000;
const SIZE = 900;
const PADDING = 120;

export function showLoading({ locale, onCancel }) {
  const strings = stringsOf(locale).loading;
  const canvas = element("canvas", { width: SIZE, height: SIZE, "aria-hidden": "true" });
  const stage = element("h1", { class: "loading-stage", text: strings.stages.films });
  const count = element("p", { class: "loading-count" });
  const fill = element("div");
  const hint = element("p", { class: "loading-hint" });
  show(
    element(
      "div",
      { class: "loading" },
      canvas,
      element(
        "div",
        { class: "loading-copy" },
        stage,
        element("div", { class: "loading-bar", "aria-hidden": "true" }, fill),
        count,
        hint,
        element("button", { class: "link", type: "button", text: strings.cancel, onclick: onCancel }),
      ),
    ),
  );
  announce(strings.stages.films);
  const hintTimer = setTimeout(() => (hint.textContent = strings.hint), HINT_AFTER);
  const stopSymbols = parade(canvas);
  const format = new Intl.NumberFormat(locale).format;

  return {
    update({ stage: current, progress }) {
      if (stage.textContent !== strings.stages[current]) {
        stage.textContent = strings.stages[current];
        announce(strings.stages[current]);
      }
      const { done, total } = progress;
      if (total) count.textContent = strings.progress(format(done), format(total));
      else count.textContent = current === "films" && done ? strings.page(format(done)) : "";
      fill.style.transform = `scaleX(${total ? done / total : 0})`;
    },
    stop() {
      clearTimeout(hintTimer);
      stopSymbols();
    },
  };
}

// Desfile dos símbolos: cada um cai na mesa como carimbo e muda a cor da parede
function parade(canvas) {
  const context = canvas.getContext("2d");
  const names = Object.keys(TEMPERAMENT_INKS).sort(() => Math.random() - 0.5);
  const began = performance.now();
  let shown = -1;
  const draw = () => {
    const seconds = (performance.now() - began) / 1000;
    const index = Math.floor(seconds / SYMBOL_SECONDS) % names.length;
    if (index !== shown) paintWall(contrastingInk(TEMPERAMENT_INKS[names[index]]));
    shown = index;
    const progress = prefersStillness() ? 1 : Math.min(1, (seconds % SYMBOL_SECONDS) / 0.25);
    const scale = ((1.5 - 0.5 * progress) * SIZE) / (1000 + PADDING * 2);
    context.setTransform(1, 0, 0, 1, 0, 0);
    context.clearRect(0, 0, SIZE, SIZE);
    context.translate(SIZE / 2, SIZE / 2);
    context.rotate(prefersStillness() ? 0 : Math.round(seconds * 3) % 2 ? 0.02 : -0.02);
    context.scale(scale, scale);
    context.translate(-500, -500);
    drawHost(context, names[index]);
  };
  draw();
  const timer = setInterval(draw, FRAME_MILLISECONDS);
  return () => clearInterval(timer);
}
