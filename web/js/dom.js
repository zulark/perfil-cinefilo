// Cria um elemento: propriedades viram atributos, "on…" vira evento e "text" vira conteúdo
export function element(tag, properties = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(properties)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "text") node.textContent = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

export function show(...nodes) {
  document.querySelector("#screen").replaceChildren(...nodes);
  window.scrollTo(0, 0);
}

export function announce(text) {
  document.querySelector("#announcer").textContent = text;
}

export function paintWall(color) {
  document.documentElement.style.setProperty("--wall", color);
  document.querySelector('meta[name="theme-color"]').content = color;
}

export const prefersStillness = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
