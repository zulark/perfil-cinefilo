import { titleBlock } from "../lettering.js";
import { CREAM, INK, leadingTemperaments } from "../palette.js";
import { FONTS, WIDTH, surface } from "../toolkit.js";
import {
  CONTENT,
  MARGIN,
  addSymbol,
  blockHeight,
  label,
  newStage,
  photoSheet,
  sceneSeed,
  stackLines,
} from "./shared.js";

const JOBS = ["director", "writer", "cinematographer", "composer"];
// Posições em fração do quadro das fotos; a última fica por cima
const FACES = {
  1: [{ x: -0.01, y: 0, width: 1.02, height: 1, angle: -0.012 }],
  2: [
    { x: -0.01, y: 0.02, width: 0.53, height: 0.98, angle: -0.015 },
    { x: 0.48, y: 0, width: 0.54, height: 0.99, angle: 0.015 },
  ],
  3: [
    { x: -0.01, y: 0.02, width: 0.52, height: 0.56, angle: -0.03 },
    { x: -0.02, y: 0.5, width: 0.52, height: 0.5, angle: 0.015 },
    { x: 0.47, y: 0, width: 0.55, height: 1, angle: 0.015 },
  ],
  4: [
    { x: 0, y: 0.02, width: 0.52, height: 0.56, angle: -0.03 },
    { x: 0.49, y: 0, width: 0.53, height: 0.52, angle: 0.02 },
    { x: -0.02, y: 0.5, width: 0.5, height: 0.5, angle: 0.015 },
    { x: 0.44, y: 0.42, width: 0.58, height: 0.58, angle: -0.015 },
  ],
};
const MAXIMUM_FACES = 4;
const TOP = 150;

export async function finalPoster(profile, strings, { title } = {}) {
  const seed = sceneSeed(profile, "final");
  const stage = newStage(profile, "final", "roll");
  const faces = profile.credits.cast.filter((person) => person.photo_path).slice(0, MAXIMUM_FACES);
  const places = FACES[faces.length] ?? [];
  const billing = billingBlock(profile, strings);
  const billingTop = 1790 - billing.height;
  const lines = titleBlock(title?.trim() || profile.persona.title, CONTENT, 480, {
    color: stage.type,
    seed: seed + 9,
  });
  const titleTop = billingTop - blockHeight(lines) - 12;
  const area = titleTop - TOP - 14;
  const papers = [stage.inks.accent, CREAM, CREAM, stage.inks.second];
  const photos = await Promise.all(
    faces.map((person, index) => {
      const face = places[index];
      const options = {
        cell: 10,
        angle: 25 + index * 15,
        size: "h632",
        contrast: 1.55,
        lift: 0.14,
        focus: 0.3,
      };
      return photoSheet(
        person.photo_path,
        face.width * WIDTH,
        face.height * area,
        papers[index],
        seed + index,
        options,
      );
    }),
  );
  photos.forEach((photo, index) => {
    const face = places[index];
    if (photo)
      stage.sheet(photo, face.x * WIDTH, TOP + face.y * area, {
        enter: index % 2 ? "right" : "left",
        at: index * 0.15,
        angle: face.angle,
      });
  });

  // Sem retrato do elenco, quem segura o cartaz é a ilustração
  if (!photos.some(Boolean)) {
    const size = Math.min(900, area * 0.95);
    const [first, second] = leadingTemperaments(profile);
    addSymbol(stage, first, second, WIDTH / 2 - size / 2, TOP + area - size, size, { at: 0.2 });
  }

  const opening = label(strings.card.filmBy(`@${profile.username}`), { size: 46, seed });
  stage.sheet(opening.canvas, MARGIN, 120, { enter: "left", at: 0.6, angle: -0.015 });

  stackLines(stage, lines, MARGIN, titleTop, { at: 0.8 });
  stage.add(billing, MARGIN, billingTop, { enter: "rise", at: 1.4 });
  return stage;
}

// Ficha técnica espremida de pé de cartaz
function billingBlock(profile, strings) {
  const { credits } = profile;
  const parts = [
    [strings.card.credits.cast, credits.cast.map((person) => person.name).join("  ")],
    ...JOBS.filter((job) => credits[job]).map((job) => [strings.card.credits[job], credits[job].name]),
  ].filter(([, names]) => names);
  if (!parts.length) return surface(CONTENT, 1);
  const context = surface(1, 1).getContext("2d");
  const [jobFont, nameFont] = [`26px ${FONTS.tall}`, `44px ${FONTS.tall}`];
  const words = parts.flatMap(([job, names]) => [
    { text: job, font: jobFont, gap: 10 },
    ...names.split("  ").map((name) => ({ text: name.toLocaleUpperCase(), font: nameFont, gap: 22 })),
  ]);
  const rows = [[]];
  let used = 0;
  for (const word of words) {
    context.font = word.font;
    word.width = context.measureText(word.text).width * 0.86;
    if (used + word.width > CONTENT && rows.at(-1).length) {
      const last = rows.at(-1).at(-1);
      rows.push(last.font === jobFont ? [rows.at(-1).pop()] : []);
      used = rows.at(-1).reduce((total, item) => total + item.width + item.gap, 0);
    }
    rows.at(-1).push(word);
    used += word.width + word.gap;
  }
  const canvas = surface(CONTENT, rows.length * 56 + 8);
  const inside = canvas.getContext("2d");
  inside.fillStyle = INK;
  rows.forEach((row, index) => {
    const width = row.reduce((total, word) => total + word.width + word.gap, 0) - row.at(-1).gap;
    let x = (CONTENT - width) / 2;
    for (const word of row) {
      inside.save();
      inside.translate(x, index * 56 + 46);
      inside.scale(0.86, 1);
      inside.font = word.font;
      inside.fillText(word.text, 0, 0);
      inside.restore();
      x += word.width + word.gap;
    }
  });
  return canvas;
}
