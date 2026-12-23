import { titleBlock } from "../lettering.js";
import { INK } from "../palette.js";
import { HEIGHT, WIDTH, grain, loadImage, surface } from "../toolkit.js";
import {
  CONTENT,
  MARGIN,
  addSymbol,
  blockHeight,
  label,
  newStage,
  sceneSeed,
  stackLines,
  textSheet,
} from "./shared.js";

const TOP = 130;
const BOTTOM = 1800;
const BORDER = 16;
const TEAR = [0.53, 0.47, 0.515, 0.45, 0.5, 0.46, 0.525, 0.48];

// Dois pôsteres rasgados ao meio e colados num filme só, que é a pessoa
export async function conflict(profile, strings) {
  if (!profile.conflict) return null;
  const { first, second, text } = profile.conflict;
  const seed = sceneSeed(profile, "conflict");
  const stage = newStage(profile, "conflict", "first");
  stage.add(lowerWall(stage.inks.second), 0, HEIGHT / 2 - 160, { enter: "rise", at: 0 });

  const sheet = textSheet(text, 960, { maximumHeight: 270, largest: 50, align: "center", seed, padding: 38 });
  const above = titleBlock(first.name, CONTENT, 230, { color: INK, seed });
  const below = titleBlock(second.name, CONTENT, 230, { color: INK, seed: seed + 5 });
  const belowTop = BOTTOM - sheet.height - 24 - blockHeight(below);
  const roomTop = TOP + blockHeight(above);
  stackLines(stage, above, MARGIN, TOP, { at: 0.25 });
  stackLines(stage, below, MARGIN, belowTop, { at: 0.45 });

  const height = Math.min(1000, belowTop - roomTop - 30);
  const width = height / 1.5;
  const posters = await Promise.all([first, second].map((side) => loadImage(side.film?.poster_path, "w780")));
  posters.forEach((image, index) => {
    if (!image) return;
    const half = tornHalf(image, width, height, index === 0);
    const shift = index ? 16 : -16;
    stage.add(
      half,
      WIDTH / 2 - width / 2 - 20 + shift,
      roomTop + (belowTop - roomTop - height) / 2 - 24 + (index ? 8 : -8),
      {
        enter: index ? "right" : "left",
        at: 0.7 + index * 0.15,
        angle: index ? 0.022 : -0.022,
      },
    );
  });
  addSymbol(stage, second.temperament, null, 30, roomTop + height * 0.6, 270, {
    at: 1,
    enter: "left",
    angle: -0.12,
  });
  addSymbol(stage, first.temperament, null, WIDTH - 290, roomTop + height * 0.12, 270, {
    at: 0.9,
    enter: "right",
    angle: 0.12,
  });
  const upperLabel = label(first.label, { size: 42, seed });
  const lowerLabel = label(second.label, { size: 42, seed: seed + 1 });
  stage.sheet(upperLabel.canvas, 40, roomTop + height * 0.2, { enter: "left", at: 1.1, angle: -0.03 });
  stage.sheet(lowerLabel.canvas, WIDTH - 40 - lowerLabel.width, roomTop + height * 0.78, {
    enter: "right",
    at: 1.25,
    angle: 0.025,
  });
  stage.sheet(sheet.canvas, 60, BOTTOM - sheet.height, { enter: "rise", at: 1.5, angle: -0.01 });
  return stage;
}

function lowerWall(color) {
  const canvas = surface(WIDTH, HEIGHT / 2 + 160);
  const context = canvas.getContext("2d");
  context.fillStyle = color;
  context.beginPath();
  context.moveTo(0, 190);
  context.lineTo(WIDTH, 20);
  context.lineTo(WIDTH, canvas.height);
  context.lineTo(0, canvas.height);
  context.fill();
  context.globalCompositeOperation = "source-atop";
  grain(context, WIDTH, canvas.height, 0.18);
  return canvas;
}

function tornHalf(image, width, height, isUpper) {
  const margin = 20;
  const canvas = surface(width + margin * 2, height + margin * 2);
  const context = canvas.getContext("2d");
  const edge = (offset) => {
    const path = new Path2D();
    TEAR.forEach((position, index) => {
      const point = [margin + (width * index) / (TEAR.length - 1), margin + height * position + offset];
      if (index) path.lineTo(...point);
      else path.moveTo(...point);
    });
    path.lineTo(margin + width, margin + (isUpper ? 0 : height));
    path.lineTo(margin, margin + (isUpper ? 0 : height));
    path.closePath();
    return path;
  };
  context.save();
  context.shadowColor = "rgba(20, 5, 30, 0.4)";
  context.shadowBlur = 8;
  context.shadowOffsetY = 8;
  context.fillStyle = "#fffaf0";
  context.fill(edge(isUpper ? 10 : -10));
  context.restore();
  context.save();
  context.clip(edge(0));
  context.drawImage(image, margin + BORDER, margin + BORDER, width - BORDER * 2, height - BORDER * 2);
  context.restore();
  return canvas;
}
