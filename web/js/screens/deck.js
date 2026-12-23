import { describe } from "../canvas/scenes/describe.js";
import { sceneList } from "../canvas/scenes/index.js";
import { HEIGHT, WIDTH, loadFonts } from "../canvas/toolkit.js";
import { announce, element, paintWall, prefersStillness, show } from "../dom.js";
import { stringsOf } from "../i18n/index.js";
import { canShareFiles, imageFile, isInAppBrowser, profileLink, saveFile, shareImage } from "../sharing.js";

const SWIPE_DISTANCE = 45;
const TITLE_LENGTH = 48;
const KEPT_NEIGHBOURS = 1;
const FRAME_MILLISECONDS = 1000 / 12;
const DOWNLOAD_PAUSE = 350;

export function showDeck({ profile, onLeave }) {
  const strings = stringsOf(profile.locale);
  const scenes = sceneList(profile);
  const stages = new Map();
  const options = { title: profile.persona.title };
  let position = -1;
  let timer = 0;
  let closed = false;

  const steps = scenes.map(() => element("li"));
  const holder = element("div", { class: "deck-stage" });
  const previous = element("button", {
    class: "deck-arrow deck-arrow-previous paper",
    type: "button",
    "aria-label": strings.deck.previous,
    text: "<",
    onclick: () => go(position - 1),
  });
  const next = element("button", {
    class: "deck-arrow deck-arrow-next paper",
    type: "button",
    "aria-label": strings.deck.next,
    text: ">",
    onclick: () => go(position + 1),
  });
  const titleInput = element("input", {
    id: "film-title",
    value: options.title,
    maxlength: TITLE_LENGTH,
    autocomplete: "off",
    oninput: retitle,
  });
  const titleField = element(
    "label",
    { class: "deck-title paper", for: "film-title", hidden: true },
    element("span", { text: strings.deck.title }),
    titleInput,
  );
  const note = element("p", { class: "deck-note", text: profile.warnings.join(" "), hidden: true });
  const share = element("button", {
    class: "stamp paper paper-dark deck-share",
    type: "button",
    text: strings.deck.share,
    onclick: shareCurrent,
  });
  const save = element("button", {
    class: "stamp paper",
    type: "button",
    text: strings.deck.save,
    onclick: saveCurrent,
  });
  const copy = element("button", {
    class: "stamp paper",
    type: "button",
    text: strings.deck.copy,
    onclick: copyLink,
  });
  const saveAll = element("button", {
    class: "stamp paper",
    type: "button",
    text: strings.deck.saveAll,
    onclick: saveEverything,
  });
  const sharesFiles = canShareFiles();
  const buttons = element(
    "div",
    { class: "deck-buttons" },
    sharesFiles && share,
    save,
    !isInAppBrowser() && saveAll,
    profile.isExample ? null : copy,
  );
  if (!sharesFiles) save.classList.add("paper-dark", "deck-share");

  show(
    element(
      "div",
      { class: "deck" },
      element(
        "div",
        { class: "deck-top" },
        element("ol", { class: "deck-steps", "aria-hidden": "true" }, ...steps),
        element("button", { class: "link", type: "button", text: strings.deck.leave, onclick: leave }),
      ),
      holder,
      element("div", { class: "deck-actions" }, note, titleField, buttons),
    ),
  );
  holder.append(previous, next);
  watchPointer();
  addEventListener("keydown", onKey);
  loadFonts().then(() => go(0));

  function stageOf(index) {
    if (!stages.has(index)) stages.set(index, scenes[index].build(strings, options));
    return stages.get(index);
  }

  async function go(index) {
    if (closed || index < 0 || index >= scenes.length || index === position) return;
    const direction = index > position ? "next" : "previous";
    const isFirst = position < 0;
    position = index;
    const stage = await stageOf(index);
    if (closed || position !== index) return;
    const card = element("canvas", {
      class: isFirst ? "deck-card" : `deck-card entering-${direction}`,
      role: "img",
      "aria-label": describe(scenes[index], profile, strings),
    });
    const height = Math.min(HEIGHT, Math.round(holder.clientHeight * Math.min(devicePixelRatio, 2)));
    card.height = height;
    card.width = Math.round((height * WIDTH) / HEIGHT);
    const old = holder.querySelectorAll(".deck-card");
    holder.append(card);
    setTimeout(() => old.forEach((node) => node.remove()), 400);
    play(stage, card);
    paintWall(stage.wall);
    steps.forEach((step, number) => step.classList.toggle("seen", number <= index));
    previous.disabled = index === 0;
    next.disabled = index === scenes.length - 1;
    titleField.hidden = scenes[index].id !== "final";
    note.hidden = index > 0 || !profile.warnings.length;
    announce(strings.deck.position(index + 1, scenes.length));
    for (const known of stages.keys()) if (Math.abs(known - index) > KEPT_NEIGHBOURS) stages.delete(known);
    if (index + 1 < scenes.length) stageOf(index + 1);
  }

  function play(stage, card) {
    clearInterval(timer);
    const context = card.getContext("2d");
    if (prefersStillness()) {
      stage.renderStill(context);
      return;
    }
    const began = performance.now();
    const draw = () => stage.render(context, (performance.now() - began) / 1000);
    draw();
    timer = setInterval(() => !document.hidden && draw(), FRAME_MILLISECONDS);
  }

  function watchPointer() {
    let start = null;
    holder.addEventListener("pointerdown", (event) => {
      start = event.target.closest("button") ? null : { x: event.clientX, y: event.clientY };
    });
    holder.addEventListener("pointerup", (event) => {
      if (!start) return;
      const [moved, climbed] = [event.clientX - start.x, event.clientY - start.y];
      start = null;
      if (Math.abs(moved) > SWIPE_DISTANCE && Math.abs(moved) > Math.abs(climbed))
        return go(position + (moved < 0 ? 1 : -1));
      if (Math.hypot(moved, climbed) > 12) return;
      const area = holder.getBoundingClientRect();
      go(position + (event.clientX - area.left < area.width * 0.33 ? -1 : 1));
    });
  }

  function onKey(event) {
    if (event.target.matches("input")) return;
    if (event.key === "ArrowRight") go(position + 1);
    if (event.key === "ArrowLeft") go(position - 1);
    if (event.key === "Escape") leave();
  }

  let titleTimer = 0;
  function retitle() {
    clearTimeout(titleTimer);
    titleTimer = setTimeout(async () => {
      options.title = titleInput.value;
      stages.delete(position);
      const stage = await stageOf(position);
      const card = [...holder.querySelectorAll(".deck-card")].at(-1);
      clearInterval(timer);
      stage.renderStill(card.getContext("2d"));
    }, 250);
  }

  const currentFile = async () => imageFile(await stageOf(position), profile, scenes[position].id);

  async function shareCurrent() {
    const file = await currentFile();
    try {
      await shareImage(file, strings.deck.message(options.title));
    } catch {
      keepOrSave(file);
    }
  }

  async function saveCurrent() {
    keepOrSave(await currentFile());
  }

  function keepOrSave(file) {
    if (isInAppBrowser()) showKeepable(file, strings);
    else saveFile(file);
  }

  async function saveEverything() {
    saveAll.disabled = true;
    for (const [index, { id }] of scenes.entries()) {
      saveFile(await imageFile(await stageOf(index), profile, id));
      if (Math.abs(index - position) > KEPT_NEIGHBOURS) stages.delete(index);
      await new Promise((resolve) => setTimeout(resolve, DOWNLOAD_PAUSE));
    }
    saveAll.disabled = false;
  }

  async function copyLink() {
    await navigator.clipboard.writeText(profileLink(profile));
    copy.textContent = strings.deck.copied;
    announce(strings.deck.copied);
    setTimeout(() => (copy.textContent = strings.deck.copy), 2000);
  }

  function leave() {
    close();
    onLeave();
  }

  function close() {
    closed = true;
    clearInterval(timer);
    clearTimeout(titleTimer);
    removeEventListener("keydown", onKey);
  }

  return { close };
}

function showKeepable(file, strings) {
  const address = URL.createObjectURL(file);
  const close = () => {
    URL.revokeObjectURL(address);
    panel.remove();
  };
  const panel = element(
    "div",
    { class: "keep", role: "dialog", "aria-modal": "true", "aria-label": strings.deck.keep },
    element("p", { text: strings.deck.keep }),
    element("img", { src: address, alt: "" }),
    element("button", {
      class: "stamp paper paper-dark",
      type: "button",
      text: strings.deck.close,
      onclick: close,
    }),
  );
  document.body.append(panel);
  panel.querySelector("button").focus();
}
