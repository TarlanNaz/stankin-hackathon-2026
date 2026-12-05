export const $ = (id) => document.getElementById(id);
export const number = (value) => value == null ? "—" : value.toLocaleString("ru-RU", {maximumFractionDigits: 2});
export const technologies = {
  none: "Без изменения", manual: "Ручное выполнение", rules_api: "Правила и API", rpa: "RPA",
  classic_ml: "Классическое ML", ocr_llm_human_review: "OCR / LLM с проверкой",
  llm_assistant: "LLM-помощник", template_automation: "Автоматизация по шаблону"
};
export const policies = {
  allow: "Автоматизация разрешена", manual_only: "Только ручное выполнение",
  human_review: "Обязательная проверка человеком"
};
export function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
export function line(label, value) {
  const row = element("p", undefined, "detail-line");
  row.append(element("b", label), document.createTextNode(value));
  return row;
}

const paths = {
  map: "M5 5h6v5H5z M13 14h6v5h-6z M8 10v6h5 M11 7h5v7",
  chart: "M4 20h16 M7 16v-5 M12 16V4 M17 16V8",
  adjustments: "M4 7h6m4 0h6M4 17h10m4 0h2 M10 4v6m4 4v6",
  upload: "M12 16V4m-5 5 5-5 5 5 M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
  print: "M7 8V3h10v5 M7 17H3V9h18v8h-4 M7 14h10v7H7z M17 11h1",
  download: "M12 4v12m-5-5 5 5 5-5 M4 16v4h16v-4",
  file: "M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6m-6 4h6",
  folder: "M3 7V5h6l2 2h10v12H3z",
  info: "M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18 M12 11v5m0-9v1",
  cycle: "M20 10a8 8 0 1 0-1 7 M20 4v6h-6 M12 7v5l3 2",
  work: "M8 7V5h8v2 M3 8h18v12H3z M3 12c5 3 13 3 18 0 M10 14h4",
  wait: "M6 3h12M6 21h12 M7 3v3c0 3 3 4 5 6-2 2-5 3-5 6v3 M17 3v3c0 3-3 4-5 6 2 2 5 3 5 6v3",
  person: "M15.5 8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0 M4 20a8 8 0 0 1 16 0",
  shield: "M12 3 4 6v5c0 5 3 8 8 10 5-2 8-5 8-10V6z M8.5 12l2.5 2.5 4.5-5",
  check: "m5 12 4 4L19 6",
  rules: "M8 6h12M8 12h12M8 18h12 M3 6l1 1 2-3 M3 12l1 1 2-3 M3 18l1 1 2-3",
  inbox: "M6 4h12l3 10v5H3v-5z M3 14h5l2 3h4l2-3h5",
  search: "M16 10a6 6 0 1 1-12 0 6 6 0 0 1 12 0 M15 15l5 5",
  send: "m3 10 18-7-6 18-3-7z M12 14l9-11",
  edit: "m4 16-1 5 5-1L20 8l-4-4z M14 6l4 4",
  reset: "M3 5v6h6 M4 10a8 8 0 1 1 1 8",
  chevron: "m8 10 4 4 4-4",
  close: "m6 6 12 12M18 6 6 18",
  play: "m8 4 12 8-12 8z",
  list: "M4 7h2m3 0h11 M4 12h2m3 0h11 M4 17h2m3 0h11",
  presentation: "M3 4h18 M5 4v12h14V4 M12 16v4 M8 21l4-3 4 3",
  layers: "m3 8 9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5",
  arrow: "M4 12h15m-5-5 5 5-5 5",
  bolt: "m13 2-8 12h6l-1 8 9-13h-7z"
};

export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const mark = document.createElementNS(ns, "path");
  mark.setAttribute("d", paths[name]);
  svg.append(mark);
  return svg;
}

export function addIcons() {
  document.querySelectorAll("[data-icon]").forEach(node => node.prepend(icon(node.dataset.icon)));
}
