export const INK = "#23102e";
export const CREAM = "#fff1d8";

// Uma tinta por temperamento
export const TEMPERAMENT_INKS = {
  enchantment: "#ffa0c2",
  romance: "#ff4f8e",
  youth: "#ffb01f",
  irony: "#ffdf3d",
  adrenaline: "#ff6426",
  other_worlds: "#12b5a0",
  reality: "#efc585",
  crime: "#d9962b",
  fear: "#ea2436",
  melancholy: "#62b8cf",
  disquiet: "#a3c940",
};
const ACCENTS = ["#ffc933", "#12b5a0", "#ff6f91", "#ff6426", "#a3c940"];
const LIGHT_BRIDGE = "#ffe0a3";
const DISTINCT = 120;
const MUDDY = 110;
const READABLE = 3;

const channels = (color) => [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16));

function distance(first, second) {
  const [a, b] = [channels(first), channels(second)];
  return Math.hypot(...a.map((value, index) => value - b[index]));
}

function luminance(color) {
  const [red, green, blue] = channels(color).map((value) => {
    const unit = value / 255;
    return unit <= 0.04045 ? unit / 12.92 : ((unit + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

export function contrast(first, second) {
  const [dark, light] = [luminance(first), luminance(second)].sort((a, b) => a - b);
  return (light + 0.05) / (dark + 0.05);
}

export const contrastingInk = (ink) => ACCENTS.find((accent) => distance(ink, accent) >= DISTINCT);

// Três tintas que nunca se confundem: as duas da pessoa e uma terceira escolhida por contraste
export function inksOf(profile) {
  const [firstId, secondId] = leadingTemperaments(profile);
  const chosen = [TEMPERAMENT_INKS[firstId]];
  const candidates = [secondId && TEMPERAMENT_INKS[secondId], ...ACCENTS].filter(Boolean);
  for (const candidate of candidates) {
    if (chosen.length < 3 && chosen.every((ink) => distance(ink, candidate) >= DISTINCT))
      chosen.push(candidate);
  }
  // Alguns pares não deixam nenhuma cor bem longe das duas: fica a mais distante que houver
  while (chosen.length < 3) chosen.push(farthestAccent(chosen));
  const [first, second, accent] = chosen;
  return { first, second, accent };
}

function farthestAccent(chosen) {
  const clearance = (accent) => Math.min(...chosen.map((ink) => distance(ink, accent)));
  return ACCENTS.reduce((best, accent) => (clearance(accent) > clearance(best) ? accent : best));
}

// Duas tintas opostas viram lama no meio do rolo; uma cor clara entre elas resolve
export function rollStops(...inks) {
  return inks.flatMap((ink, index) => {
    const next = inks[index + 1];
    if (!next) return [ink];
    const middle = channels(ink).map((value, channel) => (value + channels(next)[channel]) / 2);
    return Math.max(...middle) - Math.min(...middle) < MUDDY ? [ink, LIGHT_BRIDGE] : [ink];
  });
}

// Tinta da letra para cada papel
export function typeInk(ground, inks) {
  if (ground !== CREAM && ground !== INK) return INK;
  const options = ground === CREAM ? [inks.first, inks.second] : [inks.accent, inks.second, inks.first];
  return options.find((ink) => contrast(ink, ground) >= READABLE) ?? (ground === CREAM ? INK : CREAM);
}

export function leadingTemperaments(profile) {
  if (profile.conflict) return [profile.conflict.first.temperament, profile.conflict.second.temperament];
  const ordered = [...profile.temperaments.items].sort((a, b) => b.level - a.level);
  return ordered.slice(0, 1).map((item) => item.id);
}
