import { fontForLength } from "../lettering.js";
import { CREAM, INK } from "../palette.js";
import { FONTS, paperSheet, surface, woodType } from "../toolkit.js";
import { CONTENT, MARGIN, label, newStage, pastedPoster, sceneSeed, textSheet } from "./shared.js";

const TALLEST = 620;
const SHORTEST = 26;
const WIDEST = 150;

export async function timeline(profile, strings) {
  const { decades, home_decade: home, oldest, text } = profile.timeline;
  if (!decades.length) return null;
  const seed = sceneSeed(profile, "timeline");
  const stage = newStage(profile, "timeline", "dark");
  const title = strings.card.decade(home).toLocaleUpperCase();
  stage.add(
    woodType(title, fontForLength(title.length), CONTENT, 330, { color: stage.type, seed }),
    MARGIN,
    130,
    { enter: "stamp" },
  );

  const sheet = textSheet(text, 960, { maximumHeight: 250, largest: 50, align: "center", seed, padding: 38 });
  stage.sheet(sheet.canvas, 60, 1800 - sheet.height, { enter: "rise", at: 1.4, angle: 0.01 });

  const base = 1800 - sheet.height - 90;
  const most = Math.max(...decades.map((entry) => entry.film_count));
  const step = Math.min(WIDEST, CONTENT / decades.length);
  const start = MARGIN + CONTENT - step * decades.length;
  decades.forEach((entry, index) => {
    const height = Math.max(SHORTEST, (entry.film_count / most) * TALLEST);
    const isHome = entry.decade === home;
    const canvas = paperSheet(step - 10, height, isHome ? stage.type : CREAM, {
      seed: seed + index,
      jitter: 9,
    });
    stage.sheet(canvas, start + index * step + 5, base - height, { enter: "grow", at: 0.4 + index * 0.06 });
    const year = surface(step, 50);
    const context = year.getContext("2d");
    context.fillStyle = CREAM;
    context.textAlign = "center";
    context.font = `${Math.min(36, step * 0.42)}px ${FONTS.tall}`;
    context.fillText(entry.decade, step / 2, 38);
    stage.add(year, start + index * step, base + 8, { enter: "none", at: 0.4 + index * 0.06 });
  });

  const poster = await pastedPoster(oldest, 270, seed);
  if (poster) {
    stage.sheet(poster.canvas, 80, 510, {
      enter: "drop",
      at: 1,
      angle: -0.05,
      sway: 0.008,
      pivot: [0.5, 0.05],
    });
    const since = label(strings.card.since(oldest.year), {
      size: 46,
      seed,
      color: stage.inks.second,
      ink: INK,
    });
    stage.sheet(since.canvas, 130, 860, { enter: "stamp", at: 1.3, angle: 0.03 });
  }
  return stage;
}
