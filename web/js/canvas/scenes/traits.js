import { titleBlock } from "../lettering.js";
import { CREAM, INK } from "../palette.js";
import { tilt } from "../stage.js";
import { FONTS, paperSheet } from "../toolkit.js";
import {
  CONTENT,
  MARGIN,
  fanPosters,
  formatCount,
  label,
  newStage,
  pastedPosters,
  sceneSeed,
  stackLines,
} from "./shared.js";

const ROW_HEIGHT = 104;
const ROW_STEP = 122;

export async function traits(profile, strings) {
  if (!profile.traits.length) return null;
  const seed = sceneSeed(profile, "traits");
  const stage = newStage(profile, "traits", "first");
  const [leader, ...others] = profile.traits;
  const rows = others.slice(0, 5).sort((a, b) => b.film_count - a.film_count);
  const rowsTop = 1810 - rows.length * ROW_STEP;

  const lines = titleBlock(leader.name, CONTENT, 420, { color: INK, seed });
  const bottom = stackLines(stage, lines, MARGIN, 130, { at: 0 });
  const room = rowsTop - bottom;
  const posters = await pastedPosters(leader.films.slice(0, 3), Math.min(440, (room - 80) / 1.5), seed);
  const postersTop = bottom + (room - (posters[0]?.height ?? 0)) / 2 - 8;
  fanPosters(stage, posters, postersTop, { at: 0.35, overlap: 0.88, seed });
  const count = label(`${formatCount(profile, leader.film_count)} ${strings.card.films(leader.film_count)}`, {
    size: 62,
    font: FONTS.heavy,
    seed,
  });
  stage.sheet(count.canvas, 1020 - count.width, postersTop + (posters[0]?.height ?? 0) - 90, {
    enter: "stamp",
    at: 0.9,
    angle: -0.05,
  });

  const most = Math.max(...rows.map((row) => row.film_count));
  rows.forEach((row, index) => {
    const amount = formatCount(profile, row.film_count);
    const width = 660 + 300 * (row.film_count / most);
    const canvas = paperSheet(width, ROW_HEIGHT, CREAM, {
      seed: seed + index + 20,
      jitter: 14,
      draw: (context) => {
        context.fillStyle = INK;
        context.font = `52px ${FONTS.slab}`;
        context.fillText(row.name, 34, 70, width - 190);
        context.textAlign = "right";
        context.font = `52px ${FONTS.heavy}`;
        context.fillText(amount, width - 34, 71);
      },
    });
    stage.sheet(canvas, MARGIN, rowsTop + index * ROW_STEP, {
      enter: "left",
      at: 1 + index * 0.1,
      angle: tilt(seed + index, 0.012),
    });
  });
  return stage;
}
