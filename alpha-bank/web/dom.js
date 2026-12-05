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
