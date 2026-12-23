import { INK } from "./palette.js";
import { FONTS, letterBox, surface, woodType } from "./toolkit.js";

const SMALL_WORDS = new Set(
  "a o as os e é de do da dos das no na nos nas em um uma com sem por pra pro ao à the of in on at and or to for an my is it with by".split(
    " ",
  ),
);
const MAXIMUM_BIG_LINES = 3;

const isSmall = (word) => SMALL_WORDS.has(word.toLowerCase());

// "Beijo no Escuro" vira três linhas de cartaz: BEIJO / no / ESCURO
export function titleLines(title) {
  const words = title.trim().split(/\s+/);
  const groups = [];
  let pending = [];
  for (const word of words) {
    if (isSmall(word)) {
      pending.push(word);
      continue;
    }
    groups.push({ small: pending, words: [word] });
    pending = [];
  }
  if (pending.length || !groups.length) groups.push({ small: [], words: pending.length ? pending : words });
  while (groups.length > MAXIMUM_BIG_LINES) {
    const lengths = groups
      .slice(1)
      .map((group, index) => textOf(groups[index]).length + textOf(group).length);
    const shortest = lengths.indexOf(Math.min(...lengths));
    const [first, second] = groups.splice(shortest, 2);
    groups.splice(shortest, 0, {
      small: first.small,
      words: [...first.words, ...second.small, ...second.words],
    });
  }
  return groups.flatMap((group, index) => {
    const ownLine = index > 0 && group.small.length > 0 && groups.length <= 2;
    if (!ownLine) return [{ text: textOf(group), small: false }];
    return [
      { text: group.small.join(" "), small: true },
      { text: group.words.join(" "), small: false },
    ];
  });
}

const textOf = (group) => [...group.small, ...group.words].join(" ");

export function fontForLength(length) {
  if (length <= 6) return FONTS.heavy;
  return length <= 9 ? FONTS.slab : FONTS.tall;
}

// Bloco de título com todas as linhas esticadas até a mesma largura
export function titleBlock(title, width, maximumHeight, { color = INK, seed = 1, gap = 24 } = {}) {
  const lines = titleLines(title).map((line) => {
    const text = line.text.toLocaleUpperCase();
    if (line.small) return { ...line, text, font: FONTS.slab, height: 92 };
    const font = fontForLength(text.length);
    const box = letterBox(text, font);
    return { ...line, text, font, height: Math.min(330, Math.max(120, (box.height / box.width) * width)) };
  });
  const gaps = gap * (lines.length - 1);
  const natural = lines.reduce((total, line) => total + line.height, 0);
  const factor = Math.min(1.25, (maximumHeight - gaps) / natural);
  return lines.map((line, index) => {
    const height = line.small ? Math.min(92, line.height * factor) : line.height * factor;
    const canvas = line.small
      ? smallLine(line, width, height, color)
      : woodType(line.text, line.font, width, height, { color, seed: seed + index });
    return { canvas, height, gap };
  });
}

function smallLine(line, width, height, color) {
  const box = letterBox(line.text, line.font);
  const textWidth = Math.min(width * 0.5, (box.width / box.height) * height);
  const canvas = surface(width, height);
  const context = canvas.getContext("2d");
  context.drawImage(
    woodType(line.text, line.font, textWidth, height, { color, wearAmount: 0 }),
    (width - textWidth) / 2,
    0,
  );
  context.fillStyle = color;
  const reach = (width - textWidth) / 2 - 34;
  for (const position of [0.08, 0.3, 0.62, 0.84]) {
    context.fillRect(0, height * position, reach, 8);
    context.fillRect(width - reach, height * position, reach, 8);
  }
  return canvas;
}

// Quebra um texto em linhas parecidas para virar cartaz só de letra
export function posterLines(text, lineCount) {
  const words = text.trim().split(/\s+/);
  const target = text.length / lineCount;
  const lines = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    const left = lineCount - lines.length;
    if (current && left > 1 && Math.abs(candidate.length - target) > Math.abs(current.length - target)) {
      lines.push(current);
      current = word;
    } else {
      current = candidate;
    }
  }
  if (current) lines.push(current);
  return lines;
}

// Escolhe quantas linhas enchem melhor a altura disponível
export function wordPoster(text, width, height, { color = INK, seed = 1, gap = 20, stretch = 1.2 } = {}) {
  const upper = text.toLocaleUpperCase();
  const longest = Math.min(12, upper.split(/\s+/).length);
  let best = null;
  for (let count = 1; count <= longest; count += 1) {
    const lines = posterLines(upper, count).map((line) => {
      const box = letterBox(line, FONTS.tall);
      return { line, height: Math.min(300, (box.height / box.width) * width) };
    });
    const total = lines.reduce((sum, line) => sum + line.height, 0) + gap * (lines.length - 1);
    const difference = Math.abs(total - height) + (total > height ? height : 0);
    if (!best || difference < best.difference) best = { lines, total, difference };
  }
  const factor = Math.min(
    stretch,
    (height - gap * (best.lines.length - 1)) / (best.total - gap * (best.lines.length - 1)),
  );
  return best.lines.map(({ line, height: natural }, index) => ({
    canvas: woodType(line, FONTS.tall, width, natural * factor, { color, seed: seed + index }),
    height: natural * factor,
    gap,
  }));
}
