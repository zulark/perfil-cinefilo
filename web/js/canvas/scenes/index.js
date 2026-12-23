import { conflict } from "./conflict.js";
import { cover } from "./cover.js";
import { directors } from "./directors.js";
import { finalPoster } from "./final-poster.js";
import { finding } from "./finding.js";
import { places } from "./places.js";
import { reading } from "./reading.js";
import { temperaments } from "./temperaments.js";
import { timeline } from "./timeline.js";
import { traits } from "./traits.js";

const MAXIMUM_FINDINGS = 3;
// Já têm cartaz próprio (décadas e países); repetir cansa
const SHOWN_ELSEWHERE = new Set(["decade_home", "country_affair"]);

// Quem só viu curtas tem os onze temperamentos iguais: um gráfico sem nada para mostrar
const hasContrast = ({ temperaments: { items } }) => new Set(items.map((item) => item.level)).size > 1;

// Ordem do filme: apresentação, leitura, provas, achados no meio para dar fôlego e cartaz no fim
export function sceneList(profile) {
  const findings = profile.findings
    .filter((entry) => !SHOWN_ELSEWHERE.has(entry.detector))
    .slice(0, MAXIMUM_FINDINGS)
    .map((entry, index) => ({
      id: `finding-${index + 1}`,
      description: entry.text,
      build: (strings) => finding(profile, strings, entry, index),
    }));
  const scene = (id, draw) => ({ id, build: (strings, options) => draw(profile, strings, options) });
  const list = [
    scene("cover", cover),
    scene("reading", reading),
    profile.conflict && scene("conflict", conflict),
    hasContrast(profile) && scene("temperaments", temperaments),
    findings[0],
    profile.traits.length && scene("traits", traits),
    profile.directors.people[0]?.film_count > 1 && scene("directors", directors),
    findings[1],
    profile.timeline?.decades.length && scene("timeline", timeline),
    profile.places.countries.length > 1 && scene("places", places),
    findings[2],
    scene("final", finalPoster),
  ];
  return list.filter(Boolean);
}
