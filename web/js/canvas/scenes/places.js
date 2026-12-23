import { fontForLength } from "../lettering.js";
import { INK } from "../palette.js";
import { FONTS, surface, woodType } from "../toolkit.js";
import { MARGIN, formatCount, newStage, sceneSeed, textSheet } from "./shared.js";

const NAME_WIDTH = 800;
const GAP = 20;
const SMALLEST = 62;
const TALLEST = 360;

// Países em letra de madeira: a altura da linha acompanha a quantidade de filmes
export async function places(profile) {
  const countries = profile.places.countries.slice(0, 8);
  if (countries.length < 2) return null;
  const seed = sceneSeed(profile, "places");
  const stage = newStage(profile, "places", "second");
  const sheet = textSheet(profile.places.text, 960, {
    maximumHeight: 250,
    largest: 50,
    align: "center",
    seed,
    padding: 38,
  });
  const room = 1800 - sheet.height - 50 - 130 - GAP * (countries.length - 1) - SMALLEST * countries.length;
  const weights = countries.map(
    (country) => Math.sqrt(country.film_count) - Math.sqrt(countries.at(-1).film_count) * 0.8,
  );
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  const heights = weights.map((weight) => Math.min(TALLEST, SMALLEST + (room * weight) / total));
  const used = heights.reduce((sum, height) => sum + height + GAP, -GAP);
  let top = 130 + (1800 - sheet.height - 50 - 130 - used) / 2;
  countries.forEach((country, index) => {
    const height = heights[index];
    const name = country.name.toLocaleUpperCase();
    stage.add(
      woodType(name, fontForLength(name.length), NAME_WIDTH, height, { color: INK, seed: seed + index }),
      MARGIN,
      top,
      { enter: "stamp", at: index * 0.12 },
    );
    const count = surface(150, height);
    const context = count.getContext("2d");
    context.fillStyle = INK;
    context.font = `52px ${FONTS.slab}`;
    context.textAlign = "right";
    context.fillText(formatCount(profile, country.film_count), 150, height - 4, 146);
    stage.add(count, 870, top, { enter: "none", at: index * 0.12 + 0.2 });
    top += height + GAP;
  });
  stage.sheet(sheet.canvas, 60, 1800 - sheet.height, { enter: "rise", at: 1.3, angle: -0.01 });
  return stage;
}
