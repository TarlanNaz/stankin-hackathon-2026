import {$, element, line, number, policies, technologies} from "./dom.js";

const approaches = {api: "Интеграция по API", rules: "Формальные правила", rpa: "RPA", ml: "Модель ML",
  genai: "Работа с документами", workflow: "Организация очереди", manual: "Ручной этап"};

export function drawMap(state, choose, edit) {
  const {process, result, mode, stepId} = state;
  const steps = mode === "as_is" ? process.steps : result.steps;
  const total = result[mode];
  const longest = Math.max(...[...process.steps, ...result.steps].map(s => s.processing_min + s.waiting_min), 1);
  $("map-summary").textContent = number(total.cycle_minutes) + " мин на заявку, из них " + number(total.waiting_minutes) + " мин ожидания";
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));
  $("route").replaceChildren(...steps.map(step => {
    const current = stepId === step.step_id;
    const li = element("li", undefined, current ? "current" : "");
    const button = element("button", undefined, "stage");
    button.setAttribute("aria-pressed", current);
    const label = element("span");
    label.append(element("strong", step.name), element("small", step.role));
    const track = element("span", undefined, "bar-track");
    track.setAttribute("aria-hidden", "true");
    for (const [field, css] of [["processing_min", "bar-work"], ["waiting_min", "bar-wait"]]) {
      const bar = element("span", undefined, css);
      bar.style.width = (step[field] / longest * 100) + "%";
      track.append(bar);
    }
    const nums = element("span", number(step.processing_min) + " / " + number(step.waiting_min), "stage-nums");
    nums.setAttribute("aria-label", "Работа " + number(step.processing_min) + ", ожидание " + number(step.waiting_min) + " минут");
    button.append(label, track, nums);
    button.onclick = () => choose(step.step_id);
    li.append(button);
    return li;
  }));
  const step = steps.find(s => s.step_id === stepId);
  const info = $("inspector");
  info.replaceChildren(element("span", step.step_id + " · " + step.role, "minor"), element("h3", step.name));
  if (step.description) info.append(element("p", step.description));
  const pair = element("div", undefined, "detail-pair");
  for (const [label, value] of [["Работа", step.processing_min], ["Ожидание", step.waiting_min]]) {
    const metric = element("span", label);
    metric.append(element("strong", number(value) + " мин"));
    pair.append(metric);
  }
  info.append(pair, element("p", policies[step.automation_policy]));
  if (step.error_rate !== undefined) info.append(element("p", "Доля ошибок в As-Is: " + number(step.error_rate * 100) + "%", "minor"));
  if (mode === "to_be") {
    const override = result.scenario.step_overrides.find(x => x.step_id === stepId) || {};
    info.append(line(technologies[step.technology], step.rationale));
    for (const [key, label] of [["processing_assumption", "Допущение по работе"], ["waiting_assumption", "Допущение по ожиданию"], ["human_control", "Контроль"]]) {
      if (override[key]) info.append(line(label, override[key]));
    }
  }
  const action = element("button", "Изменить этап в To-Be");
  action.onclick = () => edit(stepId);
  info.append(action);
}

export function drawFindings(report, selected, onSelection) {
  $("analysis-summary").textContent = report.summary;
  document.querySelector(".selection").hidden = !report.findings.length;
  const list = $("finding-list");
  list.replaceChildren();
  let idx = 0;
  for (const finding of report.findings) {
    const article = element("article", undefined, "finding");
    article.append(element("h3", finding.step_name), element("p", finding.signals.map(s => s.explanation).join(" "), "signals"),
      element("p", finding.constraint, "signals"));
    for (const m of finding.measures) {
      const key = JSON.stringify([finding.step_id, m.technology]);
      const row = element("div", undefined, "measure");
      const check = element("input");
      check.type = "checkbox";
      check.id = "measure-" + (++idx);
      check.checked = selected.has(key);
      check.onchange = () => onSelection(key, check.checked);
      const body = element("div");
      const label = element("label");
      label.htmlFor = check.id;
      label.append(element("strong", approaches[m.technology]), document.createTextNode(" — " + m.action));
      body.append(label);
      if (m.hypothesis) {
        const h = m.hypothesis;
        const field = h.field === "waiting_min" ? "Ожидание" : "Работа";
        body.append(element("p", field + ": " + number(h.before_min) + " → " + number(h.after_min) + " мин по гипотезе.", "muted"));
      }
      const details = element("details");
      details.append(element("summary", "Основание и проверка"), line("Почему подходит", m.rationale));
      if (m.hypothesis) details.append(line("Допущение", m.hypothesis.assumption));
      details.append(line("Риск", m.risk), line("Как проверить на пилоте", m.pilot_check));
      body.append(details);
      row.append(check, body);
      article.append(row);
    }
    list.append(article);
  }
}

export function drawComparison(process, result) {
  const {scenario, as_is: before, to_be: after, context, delta} = result;
  $("scenario-name").textContent = scenario.name;
  $("scenario-detail").textContent = scenario.note || ("Этапов с заданными параметрами: " + scenario.step_overrides.length + " из " + process.steps.length + ".");
  $("reference").hidden = process.process_id !== "P001";
  $("effect").replaceChildren(element("strong", number(delta.gross_labor_saving_rub_per_month) + " ₽/мес"),
    element("span", "Условная валовая экономия трудозатрат"));
  const body = $("metrics");
  body.replaceChildren();
  const metrics = [["active_minutes", "Работа, мин/заявку", "active_reduction_percent"],
    ["waiting_minutes", "Ожидание, мин/заявку"], ["cycle_minutes", "Полный цикл, мин/заявку", "cycle_reduction_percent"],
    ["monthly_labor_hours", "Трудозатраты, ч/мес"], ["monthly_labor_cost_rub", "Стоимость труда, ₽/мес"]];
  for (const [key, label, percent] of metrics) {
    const diff = before[key] - after[key];
    const change = number(diff) + (percent ? " (" + (delta[percent] == null ? "—" : number(delta[percent]) + "%") + ")" : "");
    const row = element("tr");
    row.append(element("th", label), element("td", number(before[key])), element("td", number(after[key])),
      element("td", change, diff > 0 ? "good" : diff < 0 ? "bad" : ""));
    body.append(row);
  }
  const hasContext = Object.keys(scenario.comparison_context || {}).length > 0;
  $("context-source").textContent = hasContext ? "Сценарные объём и ставка применены к обеим колонкам." : "Исходные объём и ставка применены к обеим колонкам.";
  $("volume").value = context.monthly_volume;
  $("rate").value = context.hourly_cost_rub;
  $("reset-context").disabled = !hasContext;
  const {planned_waiting_cut: cut, cycle_without_waiting_cuts: upper} = result.sensitivity;
  $("sensitivity").hidden = !cut;
  const slider = $("realized");
  slider.oninput = () => {
    const share = Number(slider.value);
    const cycle = upper - cut * share / 100;
    $("share").textContent = share + "%";
    $("stress-result").textContent = "Цикл составит " + number(cycle) + " мин. Работа займёт " +
      number(after.active_minutes) + " мин при любой доле сокращения очереди.";
  };
  slider.oninput();
}
