import { titleBlock } from "../lettering.js";
import { CREAM, leadingTemperaments } from "../palette.js";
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
  textSheet,
} from "./shared.js";

const TITLE_TOP = 226;
const BOTTOM = 1800;

export async function cover(profile, strings) {
  const seed = sceneSeed(profile, "cover");
  const stage = newStage(profile, "cover", "roll");
  const [first, second] = leadingTemperaments(profile);
  const lines = titleBlock(profile.persona.title, CONTENT, 640, { color: stage.type, seed });
  const tagline = textSheet(profile.persona.tagline, 940, {
    maximumHeight: 250,
    largest: 50,
    align: "center",
    seed,
    padding: 38,
  });
  const photosTop = TITLE_TOP + blockHeight(lines) + 10;
  const photosHeight = BOTTOM - tagline.height - photosTop + 40;
  const cast = profile.credits.cast.filter((person) => person.photo_path).slice(0, 2);
  const photoWidth = cast.length > 1 ? 570 : 1110;
  const photos = await Promise.all(
    cast.map((person, index) =>
      photoSheet(
        person.photo_path,
        photoWidth,
        photosHeight,
        index ? CREAM : stage.inks.accent,
        seed + index,
        { cell: 10, angle: index ? 40 : 25, size: "h632", contrast: 1.5, lift: 0.12 },
      ),
    ),
  );
  photos.forEach((photo, index) => {
    if (photo)
      stage.sheet(photo, index ? 525 : -15, photosTop, {
        enter: index ? "right" : "left",
        at: 0.5 + index * 0.1,
        angle: index ? 0.012 : -0.014,
      });
  });
  const opening = label(strings.card.starring(`@${profile.username}`), { size: 50, seed });
  stage.sheet(opening.canvas, MARGIN, 118, { enter: "left", at: 0, angle: -0.02 });
  stackLines(stage, lines, MARGIN, TITLE_TOP, { at: 0.2 });
  const size = Math.min(700, photosHeight * 0.95);
  addSymbol(stage, first, second, 540 - size / 2, BOTTOM - tagline.height - size + 45, size, { at: 0.9 });
  stage.sheet(tagline.canvas, 70, BOTTOM - tagline.height, { enter: "rise", at: 1.5, angle: 0.012 });
  return stage;
}
