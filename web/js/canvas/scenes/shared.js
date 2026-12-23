import { BRAND } from "../../brand.js";
import { CREAM, INK, inksOf, rollStops, typeInk } from "../palette.js";
import { Stage, tilt } from "../stage.js";
import { pairPieces } from "../symbols.js";
import {
  FONTS,
  HEIGHT,
  WIDTH,
  fitSize,
  halftone,
  inkRoll,
  loadImage,
  paperSheet,
  richText,
  seedOf,
  surface,
  woodType,
  letterBox,
} from "../toolkit.js";

export const MARGIN = 60;
export const CONTENT = WIDTH - MARGIN * 2;
const SYMBOL_BOX = 1000;
const SYMBOL_PADDING = 160;

export const sceneSeed = (profile, name) => seedOf(`${profile.username}/${name}`);
export const formatCount = (profile, count) => new Intl.NumberFormat(profile.locale).format(count);

const GROUNDS = {
  roll: (inks) => rollStops(inks.first, inks.second, inks.accent),
  sunset: (inks) => rollStops(inks.accent, inks.first),
  first: (inks) => [inks.first],
  second: (inks) => [inks.second],
  accent: (inks) => [inks.accent],
  cream: () => [CREAM],
  dark: () => [INK],
};

// Cor da parede em volta do cartaz na tela, sempre diferente da do papel
const WALLS = {
  roll: "accent",
  sunset: "second",
  first: "accent",
  second: "first",
  accent: "second",
  cream: "first",
  dark: "second",
};

// Cada cena escolhe seu papel; a letra recebe a tinta que contrasta com ele
export function newStage(profile, name, ground = "roll") {
  const inks = inksOf(profile);
  const stops = GROUNDS[ground](inks);
  const background = inkRoll(stops, sceneSeed(profile, name));
  const stage = new Stage(background);
  stage.inks = inks;
  stage.type = typeInk(stops[0], inks);
  stage.wall = inks[WALLS[ground]];
  sign(background.getContext("2d"), profile, ground === "dark" ? CREAM : INK);
  return stage;
}

// Assinatura do cartaz: fica em toda imagem que sai do site
function sign(context, profile, color) {
  context.fillStyle = color;
  context.font = `30px ${FONTS.heavy}`;
  context.textBaseline = "alphabetic";
  context.fillText(`@${profile.username}`, MARGIN, HEIGHT - 48);
  context.textAlign = "right";
  context.fillText(BRAND.toLocaleLowerCase(), WIDTH - MARGIN, HEIGHT - 48);
  context.textAlign = "left";
}

// Empilha linhas de letra de madeira e devolve onde o bloco termina
export function stackLines(stage, lines, x, y, { at = 0, step = 0.14, enter = "stamp" } = {}) {
  let top = y;
  lines.forEach((line, index) => {
    stage.add(line.canvas, x, top, { enter, at: at + index * step });
    top += line.height + line.gap;
  });
  return top - (lines.at(-1)?.gap ?? 0);
}

export function textSheet(text, width, options = {}) {
  const {
    maximumHeight = 400,
    largest = 52,
    smallest = 28,
    align = "left",
    seed = 1,
    color = CREAM,
    ink = INK,
    marker = null,
    weight = 500,
    padding = 46,
  } = options;
  if (!text) return { canvas: null, height: 0 };
  const inner = width - padding * 2;
  const size = fitSize(text, inner, maximumHeight - padding * 2, { largest, smallest, weight });
  const height =
    richText(surface(1, 1).getContext("2d"), text, 0, 0, inner, { size, weight, draw: false }) + padding * 2;
  const canvas = paperSheet(width, height, color, {
    seed,
    draw: (context) =>
      richText(context, text, padding, padding, inner, { size, weight, align, color: ink, marker }),
  });
  return { canvas, height };
}

// Tira escura de papel com uma linha de letra dentro
export function label(
  text,
  { size = 46, font = FONTS.slab, color = INK, ink = CREAM, seed = 1, padding = 30 } = {},
) {
  const context = surface(1, 1).getContext("2d");
  context.font = `${size}px ${font}`;
  const width = context.measureText(text).width + padding * 2;
  const height = size * 1.55;
  const canvas = paperSheet(width, height, color, {
    seed,
    jitter: 10,
    draw: (inside) => {
      inside.font = `${size}px ${font}`;
      inside.fillStyle = ink;
      inside.textBaseline = "alphabetic";
      inside.fillText(text, padding, height / 2 + size * 0.36);
    },
  });
  return { canvas, width, height };
}

export async function printedPhoto(path, width, height, options = {}) {
  const image = await loadImage(path, options.size ?? "w500");
  return image && halftone(image, width, height, { cell: 9, focus: 0.12, ...options });
}

// Retrato em retícula impresso num papel colorido recortado
export async function photoSheet(path, width, height, color, seed, options = {}) {
  const photo = await printedPhoto(path, width, height, options);
  return (
    photo &&
    paperSheet(width, height, color, { seed, jitter: 30, draw: (context) => context.drawImage(photo, 0, 0) })
  );
}

export const blockHeight = (lines) => lines.reduce((total, line) => total + line.height + line.gap, 0);

// Pôster de verdade colado no muro, com a borda branca do papel
export async function pastedPoster(film, width, seed) {
  const image = await loadImage(film?.poster_path, "w500");
  if (!image) return null;
  const border = 14;
  const height = width * 1.5;
  const canvas = paperSheet(width, height, CREAM, {
    seed,
    jitter: 8,
    draw: (context) => context.drawImage(image, border, border, width - border * 2, height - border * 2),
  });
  return { canvas, width, height };
}

export async function pastedPosters(films, width, seed) {
  const posters = await Promise.all(films.map((film, index) => pastedPoster(film, width, seed + index)));
  return posters.filter(Boolean);
}

// Leque de pôsteres centralizado na faixa pedida
export function fanPosters(
  stage,
  posters,
  y,
  { at = 0.4, overlap = 0.86, left = MARGIN, width = CONTENT, seed = 1 } = {},
) {
  if (!posters.length) return;
  const step =
    posters.length > 1
      ? Math.min(posters[0].width * overlap, (width - posters[0].width) / (posters.length - 1))
      : 0;
  const start = left + (width - posters[0].width - step * (posters.length - 1)) / 2;
  posters.forEach((poster, index) => {
    const middle = index - (posters.length - 1) / 2;
    stage.sheet(poster.canvas, start + step * index, y + Math.abs(middle) * 18, {
      enter: "drop",
      at: at + index * 0.12,
      angle: middle * 0.05 + tilt(seed + index, 0.025),
      sway: 0.006,
      pivot: [0.5, 0.05],
    });
  });
}

export function addSymbol(stage, first, second, x, y, size, { at = 0.5, enter = "rise", angle = 0 } = {}) {
  const box = SYMBOL_BOX + SYMBOL_PADDING * 2;
  const scale = size / SYMBOL_BOX;
  pairPieces(first, second).forEach(({ draw, pivot, sway }, index) => {
    const canvas = surface(box * scale, box * scale);
    const context = canvas.getContext("2d");
    context.scale(scale, scale);
    context.translate(SYMBOL_PADDING, SYMBOL_PADDING);
    draw(context);
    stage.add(canvas, x - SYMBOL_PADDING * scale, y - SYMBOL_PADDING * scale, {
      enter: index ? "drop" : enter,
      at: at + index * 0.3,
      angle,
      sway,
      pivot: pivot.map((value) => (value + SYMBOL_PADDING) / box),
    });
  });
}

// Letra de madeira sem esticar além do natural: altura fixa e largura até o limite
export function fittedType(text, font, maximumWidth, height, options) {
  const box = letterBox(text, font);
  const width = Math.min(maximumWidth, (box.width / box.height) * height);
  return { canvas: woodType(text, font, width, height, options), width, height };
}
