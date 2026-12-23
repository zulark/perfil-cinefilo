import { CREAM, INK } from "./palette.js";

export const WIDTH = 1080;
export const HEIGHT = 1920;
export const FONTS = {
  heavy: '"Bowlby One", Impact, sans-serif',
  slab: '"Alfa Slab One", Rockwell, serif',
  tall: '"Anton", Impact, sans-serif',
  text: '"Archivo Narrow", "Arial Narrow", sans-serif',
};
const IMAGE_HOST = "https://image.tmdb.org/t/p/";

// Sorteio com semente: a mesma pessoa recebe sempre o mesmo recorte
export function random(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

export function seedOf(text) {
  let seed = 2166136261;
  for (const character of text) seed = Math.imul(seed ^ character.codePointAt(0), 16777619);
  return seed >>> 0;
}

export function surface(width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.ceil(width));
  canvas.height = Math.max(1, Math.ceil(height));
  return canvas;
}

export async function loadFonts() {
  const samples = [FONTS.heavy, FONTS.slab, FONTS.tall].map((font) => `40px ${font}`);
  samples.push(`500 40px ${FONTS.text}`, `700 40px ${FONTS.text}`, `italic 500 40px ${FONTS.text}`);
  await Promise.all(samples.map((font) => document.fonts.load(font, "Aãçéłő")));
}

const loadedImages = new Map();

// Imagem que falha vira null: a cena desenha sem ela em vez de quebrar
export function loadImage(path, size = "w500") {
  if (!path) return Promise.resolve(null);
  const address = `${IMAGE_HOST}${size}${path}`;
  if (!loadedImages.has(address)) {
    const image = new Image();
    image.crossOrigin = "anonymous";
    image.src = address;
    loadedImages.set(
      address,
      image
        .decode()
        .then(() => image)
        .catch(() => null),
    );
  }
  return loadedImages.get(address);
}

function coverCrop(image, width, height, { focus = 0.25, zoom = 1 } = {}) {
  const canvas = surface(width, height);
  const scale = Math.max(width / image.width, height / image.height) * zoom;
  const [drawnWidth, drawnHeight] = [image.width * scale, image.height * scale];
  canvas
    .getContext("2d", { willReadFrequently: true })
    .drawImage(image, (width - drawnWidth) / 2, (height - drawnHeight) * focus, drawnWidth, drawnHeight);
  return canvas;
}

function luminanceOf(canvas, contrast, lift) {
  const { data } = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
  const values = new Float32Array(canvas.width * canvas.height);
  const histogram = new Uint32Array(256);
  for (let index = 0; index < values.length; index += 1) {
    const value = data[index * 4] * 0.3 + data[index * 4 + 1] * 0.59 + data[index * 4 + 2] * 0.11;
    values[index] = value;
    histogram[value | 0] += 1;
  }
  // Meio equalizada: foto escura demais ou lavada demais ainda vira retrato legível
  const tones = new Float32Array(256);
  let seen = 0;
  histogram.forEach((count, tone) => {
    seen += count;
    tones[tone] = (seen / values.length) * 0.5 + (tone / 255) * 0.5;
  });
  return values.map((value) => Math.min(1, Math.max(0, (tones[value | 0] - 0.5) * contrast + 0.5 + lift)));
}

// Retícula de impressão barata: pontos maiores onde a foto é mais escura
export function halftone(image, width, height, options = {}) {
  const { cell = 9, angle = 25, color = INK, contrast = 1.45, lift = 0.1 } = options;
  const values = luminanceOf(coverCrop(image, width, height, options), contrast, lift);
  const canvas = surface(width, height);
  const context = canvas.getContext("2d");
  const [cosine, sine] = [Math.cos((angle * Math.PI) / 180), Math.sin((angle * Math.PI) / 180)];
  const reach = Math.hypot(width, height) / 2;
  context.fillStyle = color;
  context.beginPath();
  for (let v = -reach; v < reach; v += cell) {
    for (let u = -reach; u < reach; u += cell) {
      const [x, y] = [width / 2 + u * cosine - v * sine, height / 2 + u * sine + v * cosine];
      if (x < 0 || y < 0 || x >= width || y >= height) continue;
      const darkness = 1 - values[Math.floor(y) * canvas.width + Math.floor(x)];
      if (darkness < 0.06) continue;
      const radius = cell * 0.74 * Math.sqrt(darkness);
      context.moveTo(x + radius, y);
      context.arc(x, y, radius, 0, Math.PI * 2);
    }
  }
  context.fill();
  return canvas;
}

let noiseTile = null;

function noise() {
  if (noiseTile) return noiseTile;
  noiseTile = surface(256, 256);
  const context = noiseTile.getContext("2d");
  const pixels = context.createImageData(256, 256);
  const next = random(7);
  for (let index = 0; index < 65536; index += 1) {
    const value = next() * 255;
    pixels.data.set([value, value, value, 255], index * 4);
  }
  context.putImageData(pixels, 0, 0);
  return noiseTile;
}

export function grain(context, width, height, alpha = 0.14) {
  context.save();
  context.globalAlpha = alpha;
  context.globalCompositeOperation = "overlay";
  context.fillStyle = context.createPattern(noise(), "repeat");
  context.fillRect(0, 0, width, height);
  context.restore();
}

// Papel de parede: rolo com uma ou mais tintas e as dobras do cartaz colado
export function inkRoll(stops, seed) {
  const canvas = surface(WIDTH, HEIGHT);
  const context = canvas.getContext("2d");
  const gradient = context.createLinearGradient(0, 0, 160, HEIGHT);
  stops.forEach((stop, index) =>
    gradient.addColorStop(stops.length > 1 ? 0.06 + (0.88 * index) / (stops.length - 1) : 0, stop),
  );
  context.fillStyle = gradient;
  context.fillRect(0, 0, WIDTH, HEIGHT);
  const next = random(seed);
  context.save();
  context.globalCompositeOperation = "soft-light";
  for (let fold = 0; fold < 22; fold += 1) {
    context.globalAlpha = 0.1 + next() * 0.14;
    context.strokeStyle = next() > 0.5 ? "#fff" : "#000";
    context.lineWidth = 2 + next() * 7;
    let [x, y] = [next() * WIDTH, next() * HEIGHT];
    context.beginPath();
    context.moveTo(x, y);
    for (let step = 0; step < 5; step += 1) {
      x += (next() - 0.5) * 260;
      y += (next() - 0.3) * 260;
      context.lineTo(x, y);
    }
    context.stroke();
  }
  context.restore();
  grain(context, WIDTH, HEIGHT, 0.2);
  return canvas;
}

// Falhas de tinta do tipo de madeira
function wear(canvas, amount, seed) {
  const context = canvas.getContext("2d");
  const next = random(seed);
  context.save();
  context.globalCompositeOperation = "destination-out";
  const marks = (canvas.width * canvas.height * amount) / 60;
  for (let mark = 0; mark < marks; mark += 1) {
    context.globalAlpha = 0.25 + next() * 0.6;
    const size = next() * next() * 5 + 0.6;
    context.beginPath();
    context.ellipse(
      next() * canvas.width,
      next() * canvas.height,
      size * (1 + next() * 2),
      size * 0.7,
      next() * 3,
      0,
      7,
    );
    context.fill();
  }
  context.restore();
}

const ruler = () => surface(1, 1).getContext("2d");

export function letterBox(text, font) {
  const context = ruler();
  context.font = `400px ${font}`;
  const metrics = context.measureText(text);
  return {
    left: metrics.actualBoundingBoxLeft,
    top: metrics.actualBoundingBoxAscent,
    width: metrics.actualBoundingBoxLeft + metrics.actualBoundingBoxRight,
    height: metrics.actualBoundingBoxAscent + metrics.actualBoundingBoxDescent,
  };
}

// Letra de madeira esticada até encostar nas bordas da caixa
export function woodType(text, font, width, height, { color = INK, wearAmount = 0.03, seed = 1 } = {}) {
  const box = letterBox(text, font);
  const canvas = surface(width, height);
  const context = canvas.getContext("2d");
  context.save();
  context.scale(width / box.width, height / box.height);
  context.font = `400px ${font}`;
  context.fillStyle = color;
  context.fillText(text, box.left, box.top);
  context.restore();
  if (wearAmount) wear(canvas, wearAmount, seed);
  return canvas;
}

// Folha recortada à mão: retângulo com cantos tortos e sombra de papel
export function paperSheet(width, height, color = CREAM, { seed = 1, jitter = 14, draw, steps = 1 } = {}) {
  const margin = 26;
  const canvas = surface(width + margin * 2, height + margin * 2);
  const context = canvas.getContext("2d");
  const next = random(seed);
  const shift = () => (next() - 0.5) * jitter;
  const corners = [
    [0, 0],
    [width, 0],
    [width, height],
    [0, height],
  ];
  const outline = new Path2D();
  corners.forEach(([x, y], corner) => {
    const [endX, endY] = corners[(corner + 1) % 4];
    for (let step = 0; step < steps; step += 1) {
      const progress = step / steps;
      const point = [
        margin + x + (endX - x) * progress + shift(),
        margin + y + (endY - y) * progress + shift(),
      ];
      if (corner + step === 0) outline.moveTo(...point);
      else outline.lineTo(...point);
    }
  });
  outline.closePath();
  context.save();
  context.shadowColor = "rgba(20, 5, 30, 0.36)";
  context.shadowBlur = 8;
  context.shadowOffsetX = 6;
  context.shadowOffsetY = 9;
  context.fillStyle = color;
  context.fill(outline);
  context.restore();
  if (draw) {
    context.save();
    context.clip(outline);
    context.translate(margin, margin);
    draw(context);
    context.restore();
  }
  return canvas;
}

// Marcação dos textos: *título de filme* em itálico, **destaque** grifado
export function parseMarkup(text) {
  return text
    .split(/(\*\*[^*]+\*\*|\*[^*]+\*)/)
    .filter(Boolean)
    .map((part) => {
      if (part.startsWith("**")) return { text: part.slice(2, -2), style: "highlight" };
      if (part.startsWith("*")) return { text: part.slice(1, -1), style: "title" };
      return { text: part, style: "plain" };
    });
}

function fontFor(style, size, weight) {
  if (style === "title") return `italic 500 ${size}px ${FONTS.text}`;
  return `${style === "highlight" ? 700 : weight} ${size}px ${FONTS.text}`;
}

function layoutWords(context, text, size, weight, width) {
  const lines = [[]];
  let used = 0;
  let pendingSpace = 0;
  for (const part of parseMarkup(text)) {
    context.font = fontFor(part.style, size, weight);
    const space = context.measureText(" ").width;
    for (const token of part.text.split(/(\s+)/).filter(Boolean)) {
      if (/^\s+$/.test(token)) {
        pendingSpace = space;
        continue;
      }
      const wordWidth = context.measureText(token).width;
      if (used + pendingSpace + wordWidth > width && used > 0 && pendingSpace > 0) {
        lines.push([]);
        used = 0;
        pendingSpace = 0;
      }
      lines.at(-1).push({ text: token, style: part.style, x: used + pendingSpace, width: wordWidth });
      used += pendingSpace + wordWidth;
      pendingSpace = 0;
    }
  }
  return lines;
}

// Texto corrido: devolve a altura usada; sem "draw", só mede
export function richText(context, text, x, y, width, options = {}) {
  const {
    size = 44,
    leading = 1.28,
    weight = 500,
    color = INK,
    align = "left",
    marker = null,
    draw = true,
  } = options;
  const lines = layoutWords(context, text, size, weight, width);
  if (!draw) return lines.length * size * leading;
  context.textAlign = "left";
  context.textBaseline = "alphabetic";
  lines.forEach((words, index) => {
    if (!words.length) return;
    const lineWidth = words.at(-1).x + words.at(-1).width;
    const start = align === "center" ? x + (width - lineWidth) / 2 : x;
    const baseline = y + index * size * leading + size * 0.86;
    if (marker) {
      context.fillStyle = marker;
      words.forEach((word, position) => {
        if (word.style !== "highlight") return;
        const following = words[position + 1];
        const reach = following?.style === "highlight" ? following.x - word.x : word.width;
        context.fillRect(start + word.x - 6, baseline - size * 0.78, reach + 12, size * 0.98);
      });
    }
    context.fillStyle = color;
    for (const word of words) {
      context.font = fontFor(word.style, size, weight);
      context.fillText(word.text, start + word.x, baseline);
    }
  });
  return lines.length * size * leading;
}

// Maior corpo de letra em que o texto cabe na caixa
export function fitSize(
  text,
  width,
  height,
  { largest = 60, smallest = 26, leading = 1.28, weight = 500 } = {},
) {
  const context = ruler();
  const paragraphs = Array.isArray(text) ? text : [text];
  for (let size = largest; size > smallest; size -= 1) {
    const gaps = (paragraphs.length - 1) * size * 0.6;
    const used = paragraphs.reduce(
      (total, paragraph) =>
        total + richText(context, paragraph, 0, 0, width, { size, leading, weight, draw: false }),
      gaps,
    );
    if (used <= height) return size;
  }
  return smallest;
}
