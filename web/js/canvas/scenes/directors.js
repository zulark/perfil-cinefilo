import { titleBlock } from "../lettering.js";
import { FONTS, WIDTH, surface, woodType } from "../toolkit.js";
import {
  CONTENT,
  MARGIN,
  blockHeight,
  fittedType,
  formatCount,
  newStage,
  printedPhoto,
  sceneSeed,
  stackLines,
  textSheet,
} from "./shared.js";

const TOP = 130;
const BOTTOM = 1800;
const ROW_STEP = 74;

export async function directors(profile, strings) {
  const [leader, ...others] = profile.directors.people;
  if (!leader) return null;
  const seed = sceneSeed(profile, "directors");
  const stage = newStage(profile, "directors", "sunset");
  const color = stage.type;
  const rows = others.slice(0, 4);
  const sheet = textSheet(profile.directors.text, 960, {
    maximumHeight: 240,
    largest: 48,
    align: "center",
    seed,
    padding: 36,
  });
  const rowsTop = BOTTOM - sheet.height - 24 - rows.length * ROW_STEP;
  const name = titleBlock(leader.name, CONTENT, 420, { color, seed: seed + 3, gap: 18 });
  const nameTop = rowsTop - blockHeight(name) - 12;

  const photoHeight = nameTop - TOP - 14;
  const photo = await printedPhoto(leader.photo_path, 660, photoHeight, {
    cell: 10,
    size: "h632",
    contrast: 1.5,
    lift: 0.12,
  });
  if (photo) stage.add(photo, WIDTH - 660, TOP, { enter: "right", at: 0.1 });
  const unitHeight = 120;
  const amount = fittedType(
    formatCount(profile, leader.film_count),
    FONTS.heavy,
    photo ? 350 : CONTENT,
    photoHeight - unitHeight - 24,
    { color, seed },
  );
  stage.add(amount.canvas, MARGIN - 10, TOP, { enter: "stamp", at: 0.35 });
  const unit = strings.card.films(leader.film_count).toLocaleUpperCase();
  stage.add(woodType(unit, FONTS.tall, 330, unitHeight, { color, seed }), MARGIN, nameTop - unitHeight - 14, {
    enter: "stamp",
    at: 0.5,
  });
  stackLines(stage, name, MARGIN, nameTop, { at: 0.7 });

  rows.forEach((person, index) => {
    const canvas = surface(CONTENT, ROW_STEP);
    const context = canvas.getContext("2d");
    context.fillStyle = color;
    context.font = `44px ${FONTS.slab}`;
    context.fillText(person.name, 0, 48, 780);
    context.textAlign = "right";
    context.fillText(formatCount(profile, person.film_count), CONTENT, 48);
    context.fillRect(0, 62, CONTENT, 5);
    stage.add(canvas, MARGIN, rowsTop + index * ROW_STEP, { enter: "left", at: 1.1 + index * 0.08 });
  });
  stage.sheet(sheet.canvas, 60, BOTTOM - sheet.height, { enter: "rise", at: 1.5, angle: -0.01 });
  return stage;
}
