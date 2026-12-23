// Ilustrações em papel recortado, numa caixa de 1000 × 1000. O temperamento mais forte dá o objeto (host),
// o segundo dá o acessório (guest). Cada objeto diz onde o acessório encosta: topo, centro ou lado.
import { CREAM, INK } from "./palette.js";
import { random } from "./toolkit.js";

const ROSE = "#ff3b5c",
  RED = "#e01f33",
  ORANGE = "#ff7a2f",
  YELLOW = "#ffd23f",
  TEAL = "#12b5a0",
  SKY = "#7cc7d8",
  GREEN = "#a3c940",
  PINK = "#ff8fb5",
  WOOD = "#b9672e";

function piece(context, path, color, { shadow = 1, rule } = {}) {
  const shape = path instanceof Path2D ? path : new Path2D(path);
  context.save();
  context.fillStyle = color;
  if (shadow) {
    context.shadowColor = "rgba(15, 3, 22, 0.4)";
    context.shadowBlur = 7 * shadow;
    context.shadowOffsetX = 5 * shadow;
    context.shadowOffsetY = 9 * shadow;
  }
  context.fill(shape, rule ?? "nonzero");
  context.restore();
  if (shadow < 0.5) return;
  // Fio na borda: peça creme não some no papel creme, nem peça escura em cima de escuro
  context.save();
  context.strokeStyle = color === INK ? "rgba(255, 241, 216, 0.55)" : "rgba(35, 16, 46, 0.3)";
  context.lineWidth = 5;
  context.stroke(shape);
  context.restore();
}

function disc(x, y, radiusX, radiusY = radiusX, rotation = 0) {
  const path = new Path2D();
  path.ellipse(x, y, radiusX, radiusY, rotation, 0, Math.PI * 2);
  return path;
}

function polygon(points) {
  const path = new Path2D();
  points.forEach(([x, y], index) => (index ? path.lineTo(x, y) : path.moveTo(x, y)));
  path.closePath();
  return path;
}

function star(x, y, radius, spikes = 5, inner = 0.45, turn = -Math.PI / 2) {
  return polygon(
    Array.from({ length: spikes * 2 }, (_, index) => {
      const distance = index % 2 ? radius * inner : radius;
      const angle = turn + (index * Math.PI) / spikes;
      return [x + Math.cos(angle) * distance, y + Math.sin(angle) * distance];
    }),
  );
}

const HOSTS = {
  enchantment: {
    // Cartola de mágico
    top: [500, 330, 1],
    center: [500, 610, 0.9],
    side: [770, 560, 0.9],
    draw(c) {
      piece(c, disc(500, 335, 300, 74), "#120718");
      piece(
        c,
        "M205 340 C230 520 262 700 268 820 C400 872 600 872 732 820 C738 700 770 520 795 340 C700 405 300 405 205 340Z",
        ROSE,
      );
      piece(c, "M243 640 C400 700 600 700 757 640 L742 742 C600 800 400 800 258 742Z", YELLOW, {
        shadow: 0.5,
      });
      piece(
        c,
        "M60 838 C180 770 260 800 268 820 C400 880 600 880 732 820 C740 800 820 770 940 838 C840 960 660 985 500 985 C340 985 160 960 60 838Z",
        ROSE,
      );
    },
  },
  romance: {
    // Boca
    top: [500, 262, 0.9],
    center: [500, 520, 0.95],
    side: [800, 560, 0.9],
    draw(c) {
      piece(
        c,
        "M30 520 C220 390 330 225 430 262 C465 275 485 305 500 312 C515 305 535 275 570 262 C670 225 780 390 970 520 C800 740 650 845 500 845 C350 845 200 740 30 520Z",
        ORANGE,
      );
      piece(
        c,
        "M120 522 C300 430 420 452 500 470 C580 452 700 430 880 522 C700 672 600 694 500 694 C400 694 300 672 120 522Z",
        "#16081d",
        { shadow: 0 },
      );
      piece(
        c,
        "M215 505 C340 455 430 466 500 484 C570 466 660 455 785 505 C700 548 600 556 500 556 C400 556 300 548 215 505Z",
        CREAM,
        { shadow: 0.3 },
      );
      piece(c, "M300 640 C380 585 620 585 700 640 C620 682 560 690 500 690 C440 690 380 682 300 640Z", ROSE, {
        shadow: 0.3,
      });
      c.save();
      c.globalAlpha = 0.35;
      piece(c, disc(300, 372, 84, 18, -0.72), CREAM, { shadow: 0 });
      c.restore();
    },
  },
  youth: {
    // Tênis de cano alto
    top: [300, 205, 0.85],
    center: [560, 610, 0.8],
    side: [800, 480, 0.85],
    draw(c) {
      piece(
        c,
        "M160 190 C260 225 370 225 455 190 C470 330 500 430 600 500 C720 560 880 570 925 690 L930 790 L110 790 C100 600 170 400 160 190Z",
        YELLOW,
      );
      piece(c, "M150 190 C250 232 380 232 465 190 L472 275 C380 312 250 312 156 275Z", CREAM, {
        shadow: 0.5,
      });
      piece(c, "M700 552 C820 585 905 610 925 690 L930 790 L690 790 C640 700 660 600 700 552Z", CREAM, {
        shadow: 0.5,
      });
      piece(c, "M85 780 L950 780 C965 850 940 880 900 885 L130 885 C90 880 75 850 85 780Z", CREAM);
      piece(c, "M85 812 L952 812 L950 838 L86 838Z", ROSE, { shadow: 0 });
      piece(c, star(300, 545, 92), TEAL, { shadow: 0.5 });
      c.save();
      c.lineCap = "round";
      c.lineWidth = 22;
      c.strokeStyle = CREAM;
      c.shadowColor = "rgba(15,3,22,.4)";
      c.shadowOffsetY = 6;
      c.shadowBlur = 4;
      for (const [x, y] of [
        [452, 350],
        [482, 425],
        [532, 492],
        [606, 545],
      ]) {
        c.beginPath();
        c.moveTo(x - 62, y + 40);
        c.lineTo(x + 40, y - 12);
        c.stroke();
      }
      c.restore();
    },
  },
  irony: {
    // Banana meio descascada
    top: [560, 90, 0.8],
    center: [540, 420, 0.8],
    side: [790, 520, 0.85],
    draw(c) {
      piece(c, "M470 560 C430 380 460 200 520 95 C545 60 600 62 618 100 C668 240 680 420 640 580Z", CREAM);
      piece(c, "M560 540 C700 470 850 520 940 650 C840 640 760 660 690 760Z", "#e8b91f");
      piece(c, "M560 540 C400 440 200 470 80 610 C210 600 320 650 400 780Z", "#e8b91f");
      piece(
        c,
        "M400 520 C480 590 620 590 700 520 C730 700 700 860 590 930 C560 950 520 950 495 930 C390 850 370 690 400 520Z",
        YELLOW,
      );
      piece(c, "M470 570 C440 700 460 820 530 915 C490 900 400 780 400 600Z", "#e8b91f", { shadow: 0 });
      piece(c, "M505 915 L585 915 L575 985 L520 985Z", WOOD, { shadow: 0.5 });
    },
  },
  adrenaline: {
    // Capacete de corrida
    top: [500, 120, 0.95],
    center: [520, 520, 0.95],
    side: [860, 640, 0.85],
    draw(c) {
      piece(
        c,
        "M90 600 C70 290 270 110 510 110 C770 110 930 300 930 560 L925 800 C900 880 840 900 760 900 L330 900 C190 890 100 780 90 600Z",
        RED,
      );
      piece(c, "M470 112 L575 114 C600 220 608 300 606 372 L448 372 C448 280 452 200 470 112Z", CREAM, {
        shadow: 0.4,
      });
      piece(
        c,
        "M250 390 C420 345 760 350 940 420 L938 650 C780 700 460 700 300 655 C250 600 235 470 250 390Z",
        "#150a1c",
        { shadow: 0.4 },
      );
      piece(c, "M285 420 C430 385 740 388 905 440 L903 505 C740 460 440 455 290 495Z", SKY, { shadow: 0 });
      piece(c, disc(180, 560, 58), CREAM, { shadow: 0.6 });
      piece(c, disc(180, 560, 24), INK, { shadow: 0 });
      for (const x of [520, 610, 700, 790])
        piece(c, `M${x} 760 l54 0 l-10 74 l-54 0Z`, "#150a1c", { shadow: 0 });
    },
  },
  other_worlds: {
    // Disco voador puxando o acessório
    top: [500, 95, 0.75],
    center: [500, 780, 0.75],
    side: [500, 780, 0.75],
    around: [500, 300, 1],
    draw(c) {
      c.save();
      c.globalAlpha = 0.9;
      piece(c, "M330 420 L670 420 L900 985 L100 985Z", YELLOW, { shadow: 0.4 });
      c.restore();
      c.save();
      c.globalAlpha = 0.5;
      piece(c, "M400 420 L600 420 L720 985 L280 985Z", CREAM, { shadow: 0 });
      c.restore();
      piece(c, "M300 270 C300 90 700 90 700 270Z", SKY);
      c.save();
      c.globalAlpha = 0.5;
      piece(c, disc(400, 190, 26, 58, 0.5), CREAM, { shadow: 0 });
      c.restore();
      piece(c, "M40 350 C160 230 840 230 960 350 C840 480 160 480 40 350Z", TEAL);
      piece(c, "M160 398 C330 455 670 455 840 398 C700 490 300 490 160 398Z", "#0b8577", { shadow: 0 });
      for (const [x, y] of [
        [190, 345],
        [345, 372],
        [500, 382],
        [655, 372],
        [810, 345],
      ])
        piece(c, disc(x, y, 30), YELLOW, { shadow: 0.4 });
    },
  },
  reality: {
    // Câmera de cinema com dois rolos
    top: [345, 95, 0.8],
    center: [430, 590, 0.62],
    side: [800, 700, 0.8],
    draw(c) {
      for (const [x, y, r] of [
        [270, 240, 178],
        [590, 215, 200],
      ]) {
        piece(c, disc(x, y, r), ORANGE);
        piece(c, disc(x, y, r * 0.2), INK, { shadow: 0 });
        for (let i = 0; i < 5; i += 1)
          piece(
            c,
            disc(x + Math.cos(i * 1.2566 + 0.3) * r * 0.6, y + Math.sin(i * 1.2566 + 0.3) * r * 0.6, r * 0.2),
            INK,
            { shadow: 0 },
          );
      }
      piece(
        c,
        "M120 405 L735 398 C750 398 758 408 758 420 L762 800 C762 815 750 822 738 822 L128 826 C112 826 104 816 104 802 L100 425 C100 412 108 405 120 405Z",
        CREAM,
      );
      piece(c, "M755 540 L945 430 L950 800 L758 690Z", ORANGE);
      piece(c, disc(430, 610, 150), INK, { shadow: 0.5 });
      piece(c, disc(430, 610, 112), SKY, { shadow: 0 });
      c.save();
      c.globalAlpha = 0.55;
      piece(c, disc(385, 562, 30, 48, 0.7), CREAM, { shadow: 0 });
      c.restore();
      piece(c, disc(660, 480, 30), RED, { shadow: 0.4 });
      piece(c, "M330 826 L520 826 L560 985 L290 985Z", ORANGE);
    },
  },
  crime: {
    // Lupa
    top: [420, 70, 0.95],
    center: [420, 420, 1],
    side: [700, 420, 0.8],
    draw(c) {
      c.save();
      c.translate(690, 690);
      c.rotate(-Math.PI / 4);
      piece(c, "M-52 0 L52 0 L66 340 C66 372 -66 372 -66 340Z", WOOD);
      piece(c, "M-60 -20 L60 -20 L60 50 L-60 50Z", YELLOW, { shadow: 0.5 });
      c.restore();
      const ring = disc(420, 420, 362);
      ring.addPath(disc(420, 420, 292));
      piece(c, ring, YELLOW, { rule: "evenodd" });
      c.save();
      c.globalAlpha = 0.92;
      piece(c, disc(420, 420, 292), CREAM, { shadow: 0 });
      c.restore();
      c.save();
      c.strokeStyle = INK;
      c.globalAlpha = 0.8;
      c.lineWidth = 13;
      c.lineCap = "round";
      c.beginPath();
      c.ellipse(420, 420, 292, 292, 0, 0, 7);
      c.clip();
      for (let i = 0; i < 10; i += 1) {
        c.beginPath();
        c.ellipse(
          420,
          500,
          22 + i * 30,
          34 + i * 40,
          0.12,
          Math.PI * (1.02 + (i % 3) * 0.05),
          Math.PI * (2.05 - (i % 4) * 0.06),
        );
        c.stroke();
        if (i > 1) {
          c.beginPath();
          c.moveTo(420 - 22 - i * 30, 520);
          c.quadraticCurveTo(420 - 30 - i * 28, 640, 400 - i * 22, 760);
          c.stroke();
          c.beginPath();
          c.moveTo(420 + 22 + i * 30, 530);
          c.quadraticCurveTo(420 + 24 + i * 27, 640, 440 + i * 20, 760);
          c.stroke();
        }
      }
      c.restore();
      c.save();
      c.globalAlpha = 0.7;
      piece(c, "M205 350 C225 250 300 190 390 178 C300 220 260 280 246 362Z", "#ffffff", { shadow: 0 });
      c.restore();
    },
  },
  fear: {
    // Mão saindo da cova
    top: [500, 60, 0.9],
    center: [510, 480, 0.8],
    side: [760, 330, 0.9],
    draw(c) {
      piece(
        c,
        "M360 960 C370 830 330 740 300 640 C250 560 170 520 140 450 C120 400 180 372 222 410 C270 450 300 480 330 500 C318 390 268 250 262 170 C262 110 330 100 350 160 C376 250 392 330 418 400 C420 290 410 160 424 82 C440 26 508 30 514 90 C520 200 512 300 520 396 C550 300 566 190 598 118 C628 66 690 88 680 150 C664 250 628 340 616 430 C660 370 690 300 734 252 C776 214 826 250 800 306 C756 400 700 480 684 590 C668 720 650 830 668 960Z",
        GREEN,
      );
      for (const [x, y, a] of [
        [304, 150, -0.2],
        [468, 80, 0],
        [644, 124, 0.25],
        [776, 270, 0.6],
        [176, 420, -0.9],
      ])
        piece(c, disc(x, y, 21, 32, a), CREAM, { shadow: 0.3 });
      c.save();
      c.strokeStyle = "rgba(35,16,46,.45)";
      c.lineWidth = 10;
      c.lineCap = "round";
      for (const d of [
        "M404 560 C450 600 540 604 596 560",
        "M392 650 C440 672 480 672 520 650",
        "M436 720 C452 780 452 840 440 900",
        "M560 720 C556 780 560 840 570 890",
      ])
        c.stroke(new Path2D(d));
      c.restore();
      piece(
        c,
        "M20 985 C70 860 210 830 300 862 C360 800 470 830 520 862 C600 806 700 820 740 866 C840 836 950 880 985 985Z",
        WOOD,
      );
      piece(
        c,
        "M20 985 C130 910 250 920 340 940 C480 900 620 920 700 940 C800 910 920 930 985 985Z",
        "#8a4a1f",
        { shadow: 0.5 },
      );
    },
  },
  melancholy: {
    // Guarda-chuva na garoa
    top: [500, 95, 0.75],
    center: [500, 700, 0.8],
    side: [730, 700, 0.8],
    draw(c) {
      const next = random(21);
      c.save();
      c.strokeStyle = SKY;
      c.lineWidth = 11;
      c.lineCap = "round";
      for (let i = 0; i < 26; i += 1) {
        const x = 30 + next() * 940,
          y = 20 + next() * 900,
          l = 40 + next() * 44;
        c.beginPath();
        c.moveTo(x, y);
        c.lineTo(x - l * 0.3, y + l);
        c.stroke();
      }
      c.restore();
      c.save();
      c.strokeStyle = WOOD;
      c.lineWidth = 30;
      c.lineCap = "round";
      c.shadowColor = "rgba(15,3,22,.4)";
      c.shadowOffsetX = 5;
      c.shadowOffsetY = 8;
      c.shadowBlur = 5;
      c.beginPath();
      c.moveTo(500, 200);
      c.lineTo(500, 860);
      c.bezierCurveTo(500, 985, 330, 985, 335, 860);
      c.stroke();
      c.restore();
      piece(
        c,
        "M60 520 C70 270 270 130 500 130 C730 130 930 270 940 520 C880 450 780 450 720 520 C670 450 560 450 500 520 C440 450 330 450 280 520 C220 450 120 450 60 520Z",
        ROSE,
      );
      piece(c, "M500 130 C400 220 300 360 280 520 C330 450 440 450 500 520Z", PINK, { shadow: 0 });
      piece(
        c,
        "M500 130 C730 130 930 270 940 520 C880 450 780 450 720 520 C700 360 600 220 500 130Z",
        "#d6264a",
        { shadow: 0 },
      );
      piece(c, "M484 80 L516 80 L522 140 L478 140Z", WOOD, { shadow: 0.4 });
    },
  },
  disquiet: {
    // Olho gigante
    top: [500, 215, 0.9],
    center: [500, 520, 0.72],
    side: [820, 520, 0.8],
    draw(c) {
      for (const [x, y, a] of [
        [215, 330, -0.72],
        [330, 250, -0.42],
        [460, 212, -0.12],
        [590, 218, 0.16],
        [712, 268, 0.46],
        [815, 345, 0.74],
      ]) {
        c.save();
        c.translate(x, y);
        c.rotate(a);
        piece(c, "M-26 20 L0 -130 L26 20Z", INK === "#23102e" ? ORANGE : INK, { shadow: 0.6 });
        c.restore();
      }
      piece(
        c,
        "M20 530 C200 270 380 200 500 200 C620 200 800 270 980 530 C800 780 620 850 500 850 C380 850 200 780 20 530Z",
        CREAM,
      );
      piece(c, disc(500, 525, 252), GREEN, { shadow: 0.5 });
      c.save();
      c.strokeStyle = "#6f8f1f";
      c.lineWidth = 12;
      for (let i = 0; i < 28; i += 1) {
        const a = (i / 28) * Math.PI * 2;
        c.beginPath();
        c.moveTo(500 + Math.cos(a) * 158, 525 + Math.sin(a) * 158);
        c.lineTo(500 + Math.cos(a) * (i % 2 ? 236 : 214), 525 + Math.sin(a) * (i % 2 ? 236 : 214));
        c.stroke();
      }
      c.restore();
      piece(c, disc(500, 525, 140), "#160920", { shadow: 0 });
      piece(c, disc(446, 462, 36, 46, 0.6), CREAM, { shadow: 0 });
    },
  },
};

// Acessórios desenhados em volta da origem, com uns 400 de largura
const GUESTS = {
  enchantment: {
    at: "top",
    draw(c) {
      piece(c, "M-190 20 L-215 -190 L-105 -90 L0 -240 L105 -90 L215 -190 L190 20Z", YELLOW);
      piece(c, "M-192 -14 L192 -14 L188 44 L-188 44Z", ORANGE, { shadow: 0.5 });
      for (const [x, y, k] of [
        [-215, -196, ROSE],
        [0, -246, ROSE],
        [215, -196, ROSE],
      ])
        piece(c, disc(x, y, 27), k, { shadow: 0.5 });
      for (const x of [-110, 0, 110]) piece(c, disc(x, 14, 19), CREAM, { shadow: 0.3 });
    },
  },
  romance: {
    at: "side",
    draw(c) {
      c.rotate(0.22);
      piece(c, "M-12 20 L12 20 L18 400 L-10 400Z", "#5f8c2a");
      piece(c, "M8 190 C70 120 150 130 180 170 C130 230 60 240 8 210Z", GREEN, { shadow: 0.5 });
      piece(c, "M-4 270 C-70 210 -140 220 -170 262 C-120 312 -50 320 -2 290Z", GREEN, { shadow: 0.5 });
      piece(c, disc(0, -45, 132, 124), RED);
      piece(c, "M-128 -60 C-90 40 60 70 120 -20 C110 100 -90 120 -128 -60Z", "#b5142a", { shadow: 0.3 });
      piece(c, "M-86 -96 C-40 -170 70 -160 92 -80 C60 -10 -60 -6 -86 -96Z", ROSE, { shadow: 0.4 });
      piece(c, "M-36 -92 C-10 -128 44 -118 44 -76 C20 -46 -28 -50 -36 -92Z", "#b5142a", { shadow: 0.2 });
    },
  },
  youth: {
    at: "side",
    draw(c) {
      c.rotate(0.3);
      piece(c, "M-26 150 L26 150 L24 360 C22 384 -22 384 -24 360Z", "#e7b676");
      piece(
        c,
        "M-120 170 L-120 -120 C-120 -270 120 -270 120 -120 L120 170 C120 190 -120 190 -120 170Z",
        ROSE,
      );
      piece(c, "M-120 170 L-120 40 L120 -50 L120 170 C120 190 -120 190 -120 170Z", YELLOW, { shadow: 0 });
      c.save();
      c.globalAlpha = 0.3;
      piece(c, "M-66 120 L-66 -120 C-66 -160 -30 -160 -30 -120 L-30 120Z", INK, { shadow: 0 });
      piece(c, "M30 120 L30 -120 C30 -160 66 -160 66 -120 L66 120Z", INK, { shadow: 0 });
      c.restore();
      piece(c, "M60 -240 C90 -200 130 -190 150 -200 L120 -90 L60 -120Z", INK, { shadow: 0 });
    },
  },
  irony: {
    at: "center",
    draw(c) {
      piece(
        c,
        "M-120 150 C-60 95 -20 110 0 130 C20 110 60 95 120 150 C190 150 230 120 250 90 C230 210 90 240 0 190 C-90 240 -230 210 -250 90 C-230 120 -190 150 -120 150Z",
        INK,
      );
      piece(c, "M-52 -30 C-40 -70 40 -70 52 -30 C100 60 78 135 0 135 C-78 135 -100 60 -52 -30Z", "#ffb07c");
      for (const s of [-1, 1]) {
        const ring = disc(s * 150, -50, 122, 108);
        ring.addPath(disc(s * 150, -50, 88, 75));
        piece(c, ring, INK, { rule: "evenodd" });
        piece(
          c,
          `M${s * 60} -196 C${s * 120} -246 ${s * 230} -236 ${s * 262} -178 C${s * 200} -196 ${s * 120} -200 ${s * 60} -160Z`,
          INK,
        );
      }
      piece(c, "M-50 -80 C-20 -98 20 -98 50 -80 L50 -52 C20 -70 -20 -70 -50 -52Z", INK, { shadow: 0.3 });
    },
  },
  adrenaline: {
    at: "top",
    draw(c) {
      c.save();
      c.strokeStyle = "#e7b676";
      c.lineWidth = 26;
      c.lineCap = "round";
      c.shadowColor = "rgba(15,3,22,.4)";
      c.shadowOffsetY = 8;
      c.shadowBlur = 5;
      c.beginPath();
      c.moveTo(0, 40);
      c.bezierCurveTo(-10, -120, 130, -60, 150, -190);
      c.stroke();
      c.restore();
      piece(c, "M-62 0 L62 0 L56 74 L-56 74Z", INK);
      piece(c, star(165, -235, 150, 9, 0.52), ORANGE);
      piece(c, star(165, -235, 96, 9, 0.52, 0), YELLOW, { shadow: 0.4 });
      piece(c, disc(165, -235, 30), CREAM, { shadow: 0 });
    },
  },
  other_worlds: {
    at: "around",
    draw(c, layer) {
      c.rotate(-0.2);
      const half = new Path2D();
      if (layer === "back") {
        half.ellipse(0, 0, 610, 175, 0, Math.PI, Math.PI * 2);
        half.ellipse(0, 0, 500, 108, 0, Math.PI * 2, Math.PI, true);
      } else {
        half.ellipse(0, 0, 610, 175, 0, 0, Math.PI);
        half.ellipse(0, 0, 500, 108, 0, Math.PI, 0, true);
      }
      half.closePath();
      piece(c, half, TEAL);
    },
  },
  reality: {
    at: "side",
    draw(c) {
      c.rotate(-0.35);
      piece(c, "M-20 60 L20 60 L26 400 L-26 400Z", CREAM);
      piece(c, "M-62 30 L62 30 L46 110 L-46 110Z", ORANGE, { shadow: 0.5 });
      piece(c, "M-105 -60 C-105 -230 105 -230 105 -60 C105 60 -105 60 -105 -60Z", "#8d8791");
      c.save();
      c.strokeStyle = INK;
      c.globalAlpha = 0.55;
      c.lineWidth = 8;
      for (let i = -2; i <= 2; i += 1) {
        c.beginPath();
        c.moveTo(-94, i * 36 - 70);
        c.lineTo(94, i * 36 - 70);
        c.moveTo(i * 38, -176);
        c.lineTo(i * 38, 26);
        c.stroke();
      }
      c.restore();
      piece(c, "M-112 -62 L112 -62 L112 -34 L-112 -34Z", ORANGE, { shadow: 0.3 });
    },
  },
  crime: {
    at: "top",
    draw(c) {
      piece(c, disc(0, 20, 330, 74), WOOD);
      piece(
        c,
        "M-200 14 C-200 -120 -190 -210 -110 -232 C-60 -240 -30 -196 0 -196 C30 -196 60 -240 110 -232 C190 -210 200 -120 200 14 C100 50 -100 50 -200 14Z",
        WOOD,
      );
      piece(c, "M-202 -48 C-100 -14 100 -14 202 -48 L202 14 C100 50 -100 50 -202 14Z", INK, { shadow: 0.3 });
      piece(c, "M120 -40 L150 -120 L178 -52Z", ROSE, { shadow: 0.4 });
    },
  },
  fear: {
    at: "side",
    draw(c) {
      c.rotate(0.5);
      piece(c, "M-46 -20 C-60 -190 -40 -330 60 -400 C70 -250 66 -120 52 -20Z", "#e9e4ea");
      piece(c, "M-46 -20 C-58 -170 -44 -300 18 -368 C-6 -240 -8 -120 -6 -20Z", "#bdb4c2", { shadow: 0 });
      piece(c, "M20 -300 C60 -330 64 -360 60 -400 C70 -300 68 -200 60 -110 C40 -160 30 -230 20 -300Z", RED, {
        shadow: 0,
      });
      piece(c, "M-72 -30 L78 -30 L78 8 L-72 8Z", INK, { shadow: 0.5 });
      piece(c, "M-44 8 L50 8 L58 220 C50 250 -40 250 -48 220Z", WOOD);
      for (const y of [60, 120, 180]) piece(c, disc(4, y, 12), YELLOW, { shadow: 0 });
    },
  },
  melancholy: {
    at: "above",
    draw(c) {
      c.save();
      c.strokeStyle = SKY;
      c.lineWidth = 16;
      c.lineCap = "round";
      for (const [x, y, l] of [
        [-200, 70, 80],
        [-110, 90, 110],
        [-10, 80, 80],
        [90, 96, 116],
        [190, 72, 84],
      ]) {
        c.beginPath();
        c.moveTo(x, y);
        c.lineTo(x - l * 0.26, y + l);
        c.stroke();
      }
      c.restore();
      piece(
        c,
        "M-250 50 C-340 40 -340 -90 -230 -90 C-220 -200 -60 -240 0 -140 C60 -210 200 -180 200 -80 C310 -90 320 50 220 50Z",
        CREAM,
      );
      piece(
        c,
        "M-250 50 C-300 44 -320 10 -312 -24 C-220 20 180 20 290 -20 C290 20 270 50 220 50Z",
        "#cfd9d6",
        { shadow: 0 },
      );
    },
  },
  disquiet: {
    at: "center",
    draw(c) {
      piece(
        c,
        "M-240 10 C-140 -140 -60 -170 0 -170 C60 -170 140 -140 240 10 C140 140 60 170 0 170 C-60 170 -140 140 -240 10Z",
        CREAM,
      );
      piece(c, disc(0, 5, 118), GREEN, { shadow: 0.4 });
      piece(c, disc(0, 5, 64), "#160920", { shadow: 0 });
      piece(c, disc(-24, -24, 18), CREAM, { shadow: 0 });
      for (const [x, y, a] of [
        [-150, -110, -0.6],
        [-78, -165, -0.3],
        [0, -184, 0],
        [78, -165, 0.3],
        [150, -110, 0.6],
      ]) {
        c.save();
        c.translate(x, y);
        c.rotate(a);
        piece(c, "M-14 10 L0 -66 L14 10Z", INK, { shadow: 0.4 });
        c.restore();
      }
    },
  },
};

function drawFangs(c) {
  for (const x of [318, 682]) piece(c, `M${x - 46} 478 L${x + 46} 482 L${x + 4} 668Z`, CREAM);
}

export function drawHost(context, temperament) {
  HOSTS[temperament].draw(context);
}

export function drawGuest(context, temperament, layer = "front") {
  GUESTS[temperament].draw(context, layer);
}

// Peças separadas do par, para cada papel balançar por conta própria. Caixa de 1000 × 1000; "pivot" é a tachinha
export function pairPieces(first, second) {
  const host = HOSTS[first];
  const guest = second && second !== first ? GUESTS[second] : null;
  if (first === "romance" && second === "fear") {
    const draw = (context) => {
      host.draw(context);
      drawFangs(context);
    };
    return [{ pivot: [500, 520], sway: 0.012, draw }];
  }
  const pieces = [{ pivot: [500, 900], sway: 0.012, draw: (context) => host.draw(context) }];
  if (!guest) return pieces;
  const [x, y, scale] = anchorOf(host, guest);
  const part = (layer) => ({
    pivot: [x, y],
    sway: 0.04,
    draw: (context) => {
      context.save();
      context.translate(x, y);
      context.scale(scale, scale);
      guest.draw(context, layer);
      context.restore();
    },
  });
  return guest.at === "around" ? [part("back"), ...pieces, part("front")] : [...pieces, part("front")];
}

function anchorOf(host, guest) {
  if (guest.at === "around") return host.around ?? [500, 560, 0.95];
  const [x, y, scale] = host[guest.at === "above" ? "top" : guest.at];
  return [x, y - (guest.at === "above" ? 70 : 0), scale * 1.18];
}

export function drawPair(context, first, second) {
  for (const { draw } of pairPieces(first, second)) draw(context);
}
