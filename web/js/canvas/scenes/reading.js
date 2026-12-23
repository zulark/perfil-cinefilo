import { wordPoster } from "../lettering.js";
import { CREAM, leadingTemperaments } from "../palette.js";
import { fitSize, paperSheet, richText, surface } from "../toolkit.js";
import { MARGIN, addSymbol, blockHeight, newStage, sceneSeed, stackLines } from "./shared.js";

const SHEET_WIDTH = 980;
const PADDING = 62;
const PARAGRAPH_GAP = 0.62;

export async function reading(profile) {
  const seed = sceneSeed(profile, "reading");
  const stage = newStage(profile, "reading", "accent");
  const [first, second] = leadingTemperaments(profile);
  const { paragraphs, verdict } = profile.reading;
  const verdictLines = wordPoster(verdict, 960, 420, { color: stage.type, seed });
  const verdictHeight = blockHeight(verdictLines);
  const available = 1800 - 130 - verdictHeight - 60;

  const inner = SHEET_WIDTH - PADDING * 2;
  const size = fitSize(paragraphs, inner, available - PADDING * 2, { largest: 50, smallest: 28 });
  const measure = surface(1, 1).getContext("2d");
  const heights = paragraphs.map((paragraph) =>
    richText(measure, paragraph, 0, 0, inner, { size, draw: false }),
  );
  const height =
    heights.reduce((total, value) => total + value, 0) +
    (paragraphs.length - 1) * size * PARAGRAPH_GAP +
    PADDING * 2;
  const canvas = paperSheet(SHEET_WIDTH, height, CREAM, {
    seed,
    jitter: 22,
    draw: (context) => {
      let top = PADDING;
      paragraphs.forEach((paragraph, index) => {
        richText(context, paragraph, PADDING, top, inner, { size, marker: stage.inks.accent });
        top += heights[index] + size * PARAGRAPH_GAP;
      });
    },
  });
  addSymbol(stage, second ?? first, null, 760, 60, 270, { at: 0.5, angle: 0.12 });
  stage.sheet(canvas, 50, 130 + Math.max(0, (available - height) * 0.4), {
    enter: "rise",
    at: 0,
    angle: -0.008,
  });
  stackLines(stage, verdictLines, MARGIN, 1810 - verdictHeight, { at: 0.9, step: 0.16 });
  return stage;
}
