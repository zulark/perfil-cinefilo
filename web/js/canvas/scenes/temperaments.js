import { CREAM, INK, contrast } from "../palette.js";
import { tilt } from "../stage.js";
import { FONTS, WIDTH, paperSheet } from "../toolkit.js";
import { addSymbol, newStage, sceneSeed, textSheet } from "./shared.js";

const SHORTEST = 420;
const LONGEST = 980;
const TOP = 130;
const BOTTOM = 1800;
const HIGHLIGHTED = 2;

// Tiras de papel saindo da parede: quanto mais forte o temperamento, mais comprida a tira
export async function temperaments(profile) {
  const seed = sceneSeed(profile, "temperaments");
  const stage = newStage(profile, "temperaments", "cream");
  const highlight = contrast(stage.inks.first, CREAM) >= 2 ? stage.inks.first : stage.inks.second;
  const items = [...profile.temperaments.items].sort((a, b) => b.level - a.level);
  const sheet = textSheet(profile.temperaments.text, 960, {
    maximumHeight: 250,
    largest: 50,
    align: "center",
    seed,
    padding: 38,
    color: stage.inks.accent,
  });
  const step = (BOTTOM - sheet.height - 30 - TOP) / items.length;
  const height = step - 18;
  items.forEach((item, index) => {
    const length = SHORTEST + (LONGEST - SHORTEST) * item.level;
    const strong = index < HIGHLIGHTED;
    const canvas = paperSheet(length + 60, height, strong ? highlight : INK, {
      seed: seed + index,
      jitter: 12,
      draw: (context) => {
        const size = height * (strong ? 0.62 : 0.5);
        context.font = `${size}px ${strong ? FONTS.heavy : FONTS.slab}`;
        context.fillStyle = strong ? INK : CREAM;
        context.fillText(item.name, 110, height / 2 + size * 0.36, length - height * 1.1 - 60);
      },
    });
    const at = index * 0.07;
    stage.sheet(canvas, -60, TOP + index * step, { enter: "left", at, angle: tilt(seed + index, 0.008) });
    const symbol = height * 1.34;
    addSymbol(stage, item.id, null, length - symbol * 0.92, TOP + index * step - symbol * 0.16, symbol, {
      at: at + 0.45,
      enter: "stamp",
    });
  });
  stage.sheet(sheet.canvas, (WIDTH - 960) / 2, BOTTOM - sheet.height, {
    enter: "rise",
    at: 1.5,
    angle: 0.01,
  });
  return stage;
}
