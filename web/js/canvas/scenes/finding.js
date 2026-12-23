import { wordPoster } from "../lettering.js";
import {
  CONTENT,
  MARGIN,
  blockHeight,
  fanPosters,
  newStage,
  pastedPosters,
  sceneSeed,
  stackLines,
  textSheet,
} from "./shared.js";

const GROUND_ORDER = ["dark", "cream", "second"];
const BOTTOM = 1800;

export async function finding(profile, strings, entry, index) {
  const seed = sceneSeed(profile, `finding-${entry.detector}`);
  const stage = newStage(profile, `finding-${index}`, GROUND_ORDER[index % GROUND_ORDER.length]);
  const films = entry.evidence.filter((film) => film.poster_path).slice(0, 3);
  const sheet = textSheet(entry.text, 960, {
    maximumHeight: 330,
    largest: 50,
    align: "center",
    seed,
    padding: 40,
  });
  const sheetTop = BOTTOM - sheet.height;
  // Sem pôster, a letra estica até quase encostar no papel
  const height = films.length ? 640 : sheetTop - 130 - 90;
  const lines = wordPoster(entry.short_text.replaceAll("*", ""), CONTENT, height, {
    color: stage.type,
    seed,
    stretch: films.length ? 1.2 : 1.6,
  });
  const postersTop = 130 + blockHeight(lines) + 20;
  const room = sheetTop - postersTop;
  const posters = await pastedPosters(films, posterWidth(films.length, room), seed);
  stackLines(stage, lines, MARGIN, 130, { at: 0 });
  if (posters.length)
    fanPosters(stage, posters, postersTop + (room - posters[0].height) / 2 - 10, { at: 0.6, seed });
  stage.sheet(sheet.canvas, 60, sheetTop, { enter: "rise", at: 1.3, angle: 0.01 });
  return stage;
}

function posterWidth(count, room) {
  const widest = { 1: 640, 2: 500, 3: 420 }[count] ?? 420;
  return Math.min(widest, (room - 60) / 1.5);
}
