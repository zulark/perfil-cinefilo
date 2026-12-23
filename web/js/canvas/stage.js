import { HEIGHT, WIDTH, random } from "./toolkit.js";

// Stop-motion: tudo anda a 12 quadros por segundo, como papel fotografado quadro a quadro
const FRAMES_PER_SECOND = 12;
const ENTRANCE_SECONDS = { stamp: 0.25, drop: 0.6, rise: 0.6, left: 0.55, right: 0.55, grow: 0.7, none: 0 };
const SHEET_MARGIN = 26;

const clamp = (value) => Math.min(1, Math.max(0, value));
const easeOut = (value) => 1 - (1 - value) ** 3;
const overshoot = (value) => 1 + 2.2 * (value - 1) ** 3 + 1.2 * (value - 1) ** 2;

export class Stage {
  constructor(background) {
    this.background = background;
    this.layers = [];
  }

  // x e y são o canto da caixa desenhada; "pivot" é a tachinha em volta da qual o papel balança
  add(canvas, x, y, { enter = "drop", at = 0, angle = 0, sway = 0, pivot = [0.5, 0.5] } = {}) {
    this.layers.push({ canvas, x, y, enter, at, angle, sway, pivot, phase: this.layers.length * 1.7 });
    return this;
  }

  // Folha de papel: desconta a margem reservada para a sombra. Sem texto não há folha
  sheet(canvas, x, y, options) {
    if (!canvas) return this;
    return this.add(canvas, x - SHEET_MARGIN, y - SHEET_MARGIN, options);
  }

  get entranceSeconds() {
    return Math.max(0, ...this.layers.map((layer) => layer.at + ENTRANCE_SECONDS[layer.enter]));
  }

  render(context, seconds) {
    const time = Math.floor(seconds * FRAMES_PER_SECOND) / FRAMES_PER_SECOND;
    context.setTransform(context.canvas.width / WIDTH, 0, 0, context.canvas.height / HEIGHT, 0, 0);
    context.drawImage(this.background, 0, 0, WIDTH, HEIGHT);
    for (const layer of this.layers) drawLayer(context, layer, time);
  }

  // Quadro final, sem balanço: é o que vai para a imagem compartilhada
  renderStill(context) {
    context.setTransform(context.canvas.width / WIDTH, 0, 0, context.canvas.height / HEIGHT, 0, 0);
    context.drawImage(this.background, 0, 0, WIDTH, HEIGHT);
    for (const layer of this.layers) drawLayer(context, { ...layer, enter: "none", at: 0, sway: 0 }, 0);
  }
}

function drawLayer(context, layer, time) {
  const { canvas, enter, pivot } = layer;
  if (time < layer.at) return;
  const duration = ENTRANCE_SECONDS[enter];
  const progress = duration ? clamp((time - layer.at) / duration) : 1;
  const [pivotX, pivotY] = [canvas.width * pivot[0], canvas.height * pivot[1]];
  let [shiftX, shiftY, scale, turn, visible] = [0, 0, 1, layer.angle, 1];

  if (enter === "stamp") {
    scale = 1.7 - 0.7 * easeOut(progress);
    context.globalAlpha = clamp(progress * 3);
  } else if (enter === "drop" || enter === "rise") {
    const remaining = 1 - overshoot(progress);
    shiftY = remaining * (enter === "drop" ? -HEIGHT * 0.7 : HEIGHT * 0.7);
    turn += remaining * 0.5;
  } else if (enter === "left" || enter === "right") {
    shiftX = (1 - overshoot(progress)) * (enter === "left" ? -WIDTH : WIDTH);
  } else if (enter === "grow") {
    visible = easeOut(progress);
  }
  if (layer.sway && progress === 1) turn += Math.sin(time * 1.6 + layer.phase) * layer.sway;

  context.save();
  context.translate(layer.x + pivotX + shiftX, layer.y + pivotY + shiftY);
  context.rotate(turn);
  context.scale(scale, scale);
  if (visible < 1) {
    const height = Math.max(1, canvas.height * visible);
    context.drawImage(
      canvas,
      0,
      canvas.height - height,
      canvas.width,
      height,
      -pivotX,
      canvas.height - height - pivotY,
      canvas.width,
      height,
    );
  } else {
    context.drawImage(canvas, -pivotX, -pivotY);
  }
  context.restore();
  context.globalAlpha = 1;
}

export function tilt(seed, amount = 0.03) {
  return (random(seed)() - 0.5) * 2 * amount;
}
