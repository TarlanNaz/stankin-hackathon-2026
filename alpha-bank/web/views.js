import {$, element, icon, line, number, policies, technologies} from "./dom.js";

const approaches = {
  api: ["Передавать данные через API", "layers"], rules: ["Сверять по правилам", "rules"],
  rpa: ["Автоматизировать ввод", "inbox"], ml: ["Проверить модель прогноза", "chart"],
  genai: ["Готовить черновик с проверкой", "file"], workflow: ["Пересмотреть очередь", "wait"],
  report_template: ["Заполнять показатели по шаблону", "chart"], manual: ["Сохранить ручной этап", "person"]
};

const stepIcons = {
  data_entry: "inbox", document_analysis: "file", rule_check: "rules", data_lookup: "search",
  expert_judgment: "person", approval: "shield", notification: "send", reporting: "chart", other: "layers"
};

function durationTrack(work, wait, scale, className) {
  const track = element("span", undefined, "bar-track " + className);
  track.setAttribute("aria-hidden", "true");
  for (const [minutes, color] of [[work, "bar-work"], [wait, "bar-wait"]]) {
    const bar = element("span", undefined, color);
    bar.style.width = (scale ? 100 * (minutes / scale) : 0) + "%";
    track.append(bar);
  }
  return track;
}

export function drawMap(state, choose, edit) {
  const {process, result, mode, stepId} = state;
  const steps = mode === "as_is" ? process.steps : result.steps;
  const total = result[mode];
  const longest = Math.max(...[...process.steps, ...result.steps].map(s => s.processing_min + s.waiting_min));
  const summary = $("map-summary");
  const cycle = element("div", undefined, "cycle-total");
  const amount = element("strong", number(total.cycle_minutes));
  amount.append(element("small", " мин"));
  cycle.append(element("span", "Полный цикл"), amount);
  const profile = element("div", undefined, "time-profile");
  const legend = element("div", undefined, "time-legend");
  for (const [label, minutes, color] of [["Работа", total.active_minutes, "work"], ["Ожидание", total.waiting_minutes, "wait"]]) {
    const item = element("span", label + " ", color);
    item.append(element("b", number(minutes) + " мин"));
    legend.append(item);
  }
  profile.append(legend, durationTrack(total.active_minutes, total.waiting_minutes, total.cycle_minutes, "total-track"));
  summary.replaceChildren(cycle, profile);
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));

  $("route").replaceChildren(...steps.map(step => {
    const active = stepId === step.step_id;
    const li = element("li", undefined, active ? "current" : "");
    const button = element("button", undefined, "stage");
    button.setAttribute("aria-pressed", active);
    const node = element("span", undefined, "stage-icon");
    node.append(icon(stepIcons[step.action_type] || "layers"));
    const label = element("span", undefined, "stage-name");
    label.append(element("strong", step.name), element("small", step.role));
    const track = durationTrack(step.processing_min, step.waiting_min, longest, "stage-track");
    const nums = element("span", undefined, "stage-nums");
    nums.append(element("b", number(step.processing_min)), document.createTextNode(" / "), element("b", number(step.waiting_min)));
    nums.setAttribute("aria-label", "Работа " + number(step.processing_min) + ", ожидание " + number(step.waiting_min) + " минут");
    button.append(node, label, track, nums);
    button.onclick = () => choose(step.step_id);
    li.append(button);
    return li;
  }));

  const step = steps.find(s => s.step_id === stepId);
  const info = $("inspector");
  const head = element("div", undefined, "stage-ident");
  const glyph = element("span", undefined, "selected-icon");
  glyph.append(icon(stepIcons[step.action_type] || "layers"));
  head.append(glyph, element("span", step.step_id), element("span", mode === "as_is" ? "As-Is" : "To-Be", "state-tag"));
  const role = element("p", step.role, "role");
  role.prepend(icon("person"));
  info.replaceChildren(head, element("h3", step.name), role);
  const pair = element("div", undefined, "detail-pair");
  const original = process.steps.find(s => s.step_id === stepId);
  for (const [label, key] of [["Работа", "processing_min"], ["Ожидание", "waiting_min"]]) {
    const metric = element("span", label);
    metric.append(element("strong", number(step[key]) + " мин"));
    if (mode === "to_be" && step[key] !== original[key]) {
      metric.append(element("small", "Было " + number(original[key]) + " мин"));
    }
    pair.append(metric);
  }
  const policy = element("p", policies[step.automation_policy], "policy");
  policy.prepend(icon("shield"));
  info.append(pair, policy);
  const details = element("details", undefined, "stage-details");
  details.append(element("summary", "Подробности этапа"));
  if (step.description) details.append(element("p", step.description));
  if (step.error_rate !== undefined) details.append(line("Доля ошибок в As-Is", number(step.error_rate * 100) + "%"));
  if (mode === "to_be") {
    const override = result.scenario.step_overrides.find(x => x.step_id === stepId) || {};
    const technology = element("p", technologies[step.technology], "technology");
    technology.prepend(icon("adjustments"));
    info.append(technology);
    details.append(line("Выбор технологии", step.rationale));
    for (const [key, label] of [["processing_assumption", "Допущение по работе"], ["waiting_assumption", "Допущение по ожиданию"]]) {
      if (override[key]) details.append(line(label, override[key]));
    }
    if (override.human_control) info.append(line("Контроль", override.human_control));
  }
  if (details.children.length > 1) info.append(details);
  const action = element("button", "Изменить этап", "edit-stage");
  action.setAttribute("aria-label", "Изменить этап в To-Be");
  action.prepend(icon("edit"));
  action.onclick = () => edit(stepId);
  const back = element("a", "К выбранному этапу", "map-back");
  back.href = "#route";
  back.onclick = event => {
    event.preventDefault();
    $("route").querySelector('[aria-pressed="true"]').focus();
  };
  info.append(action, back);
}

function drawScreening(process, thresholds) {
  const values = $("screening-values");
  values.replaceChildren();
  for (const [label, kind] of [["Работа", "processing"], ["Ожидание", "waiting"]]) {
    const field = kind + "_min";
    const longest = process.steps.reduce((best, step) => step[field] > best[field] ? step : best);
    const total = process.steps.reduce((sum, step) => sum + step[field], 0);
    const observed = element("td", number(longest[field]) + " мин · " + (total ? number(100 * (longest[field] / total)) + "%" : "—"));
    observed.append(element("small", longest.name));
    const limit = number(thresholds[field]) + " мин и " + number(100 * thresholds[kind + "_share"]) + "%";
    const row = element("tr");
    row.append(element("th", label), observed, element("td", limit));
    values.append(row);
  }
}

export function drawFindings(process, report, selected, onSelection) {
  const hasFindings = report.findings.length > 0;
  $("no-change").hidden = hasFindings;
  $("analysis-summary").textContent = hasFindings ? "" : report.summary;
  if (!hasFindings) drawScreening(process, report.thresholds);
  document.querySelector(".selection").hidden = !hasFindings;
  const list = $("finding-list");
  list.replaceChildren();
  list.hidden = !hasFindings;
  let index = 0;
  for (const finding of report.findings) {
    const article = element("article", undefined, "finding");
    const facts = element("div", undefined, "finding-facts");
    facts.append(element("h3", finding.step_name));
    const signals = element("div", undefined, "signals");
    for (const signal of finding.signals) {
      const waiting = signal.kind === "waiting";
      const tag = element("span", (waiting ? "Ожидание " : "Работа ") + number(signal.minutes) + " мин");
      tag.prepend(icon(waiting ? "wait" : "work"));
      tag.title = signal.explanation;
      signals.append(tag);
    }
    facts.append(signals);
    const measures = element("div", undefined, "finding-measures");
    for (const measure of finding.measures) {
      const key = JSON.stringify([finding.step_id, measure.technology]);
      const row = element("div", undefined, "measure");
      const check = element("input");
      check.type = "checkbox";
      check.id = "measure-" + (++index);
      check.checked = selected.has(key);
      check.onchange = () => onSelection(key, check.checked);
      const label = element("label", undefined, "measure-choice");
      label.htmlFor = check.id;
      const [title, symbol] = approaches[measure.technology];
      const name = element("strong", title);
      name.prepend(icon(symbol));
      label.append(check, name);
      const h = measure.hypothesis;
      if (h) {
        const estimate = element("span", number(h.before_min) + " → " + number(h.after_min) + " мин", "estimate");
        estimate.title = (h.field === "waiting_min" ? "Ожидание" : "Работа") + " по гипотезе";
        estimate.prepend(element("small", "Гипотеза "));
        label.append(estimate);
      }
      const details = element("details", undefined, "evidence");
      const toggle = element("summary");
      toggle.setAttribute("aria-label", "Обоснование меры «" + title + "»");
      toggle.title = "Обоснование, ограничения и риск";
      toggle.append(icon("chevron"));
      const body = element("div", undefined, "evidence-body");
      body.append(line("Признаки", finding.signals.map(s => s.explanation).join(" ")),
        line("Что изменить", measure.action), line("Почему подходит", measure.rationale),
        line("Ограничение", finding.constraint));
      if (h) body.append(line("Допущение", h.assumption));
      body.append(line("Риск", measure.risk), line("Проверка на пилоте", measure.pilot_check));
      details.append(toggle, body);
      row.append(label, details);
      measures.append(row);
    }
    article.append(facts, measures);
    list.append(article);
  }
}

function signedMinutes(value) {
  if (!value) return "0";
  const displayed = number(Math.abs(value));
  return (value > 0 ? "+" : "−") + (displayed === "0" ? "<0,01" : displayed);
}

function drawContributions(process, result, inspect) {
  const panel = $("contributions");
  const rows = result.steps.map((step, index) => {
    const original = process.steps[index];
    const work = original.processing_min - step.processing_min;
    const wait = original.waiting_min - step.waiting_min;
    return {step, work, wait, cycle: work + wait};
  }).filter(row => row.work !== 0 || row.wait !== 0);
  panel.hidden = !rows.length;
  if (panel.hidden) {
    panel.open = false;
    return;
  }
  rows.sort((a, b) => Math.abs(b.cycle) - Math.abs(a.cycle));
  const total = result.delta;
  $("cycle-gain").textContent = signedMinutes(total.cycle_saved_per_case_min) + " мин";
  const cells = values => values.map(value => element("td", signedMinutes(value), value > 0 ? "good" : value < 0 ? "bad" : ""));
  $("contribution-values").replaceChildren(...rows.map(({step, work, wait, cycle}) => {
    const row = element("tr"), name = element("th");
    name.scope = "row";
    const link = element("button", step.name, "step-link");
    link.type = "button";
    link.dataset.step = step.step_id;
    link.append(icon("arrow"));
    link.onclick = () => inspect(step.step_id);
    name.append(link);
    row.append(name, ...cells([work, wait, cycle]));
    return row;
  }));
  const footer = element("tr");
  footer.append(element("th", "Весь процесс"), ...cells([total.active_saved_per_case_min,
    result.as_is.waiting_minutes - result.to_be.waiting_minutes, total.cycle_saved_per_case_min]));
  $("contribution-total").replaceChildren(footer);
}

export function drawComparison(process, result, inspect) {
  const {scenario, as_is: before, to_be: after, context, delta} = result;
  $("scenario-name").textContent = scenario.name;
  $("scenario-detail").textContent = scenario.note || ("Этапов с заданными параметрами: " + scenario.step_overrides.length + " из " + process.steps.length + ".");
  const effect = $("effect");
  effect.replaceChildren();
  const money = element("div");
  money.append(element("span", "Условная экономия труда"), element("strong", number(delta.gross_labor_saving_rub_per_month) + " ₽/мес"));
  const hours = element("div");
  hours.append(element("span", "Высвобождаемые часы"), element("strong", number(delta.monthly_labor_hours_saved) + " ч/мес"));
  effect.append(money, hours);
  effect.classList.toggle("negative", delta.monthly_labor_hours_saved < 0);
  const bars = $("cycle-bars");
  bars.replaceChildren();
  const longest = Math.max(1, before.cycle_minutes, after.cycle_minutes);
  for (const [label, metrics] of [["As-Is", before], ["To-Be", after]]) {
    const row = element("div", undefined, "cycle-row");
    const track = element("span", undefined, "cycle-track");
    track.setAttribute("aria-hidden", "true");
    const fill = element("span");
    fill.style.width = (metrics.cycle_minutes / longest * 100) + "%";
    track.append(fill);
    row.append(element("span", label), track, element("b", number(metrics.cycle_minutes) + " мин"));
    bars.append(row);
  }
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
  drawContributions(process, result, inspect);
  const hasContext = Object.keys(scenario.comparison_context || {}).length > 0;
  $("context-source").textContent = hasContext ? "Сценарные значения для As-Is и To-Be." : "Исходные значения для As-Is и To-Be.";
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
    $("stress-result").textContent = "Цикл " + number(cycle) + " мин · Работа " + number(after.active_minutes) + " мин";
  };
  slider.oninput();
}

export function drawVariant(variant, current) {
  $("variant-result").hidden = !variant;
  const rows = $("variant-values");
  rows.replaceChildren();
  if (!variant) return;
  $("variant-title").textContent = "Вариант: " + variant.label;
  for (const [label, key] of [["Работа", "active_minutes"], ["Ожидание", "waiting_minutes"], ["Цикл", "cycle_minutes"]]) {
    const row = element("tr");
    row.append(element("th", label), element("td", number(variant.metrics[key])), element("td", number(current[key])));
    rows.append(row);
  }
}

export function preparePrintReport(process, result, variant) {
  const {scenario, context, delta} = result;
  const report = $("print-report");
  const table = $("metrics").closest("table").cloneNode(true);
  table.querySelector("tbody").removeAttribute("id");
  report.replaceChildren(element("p", "FiveDegrees · AI Process Architect", "report-brand"),
    element("h1", process.name), element("h2", scenario.name),
    element("p", process.process_id + " · " + number(context.monthly_volume) + " заявок в месяц · " + number(context.hourly_cost_rub) + " ₽/ч"));
  if (scenario.note) report.append(element("p", scenario.note));
  report.append(table, element("p", "Условная экономия труда — " + number(delta.gross_labor_saving_rub_per_month) +
    " ₽/мес при сокращении работы на " + number(delta.monthly_labor_hours_saved) + " ч/мес. Внедрение и сопровождение оцениваются отдельно."));
  if (variant) report.append($("variant-values").closest("table").cloneNode(true));
  for (const duplicate of report.querySelectorAll("[id]")) duplicate.removeAttribute("id");
  const originals = new Map(process.steps.map(s => [s.step_id, s]));
  const projected = new Map(result.steps.map(s => [s.step_id, s]));
  if (scenario.step_overrides.length) report.append(element("h2", "Изменения и допущения"));
  for (const change of scenario.step_overrides) {
    const original = originals.get(change.step_id), after = projected.get(change.step_id);
    const section = element("section", undefined, "report-step");
    section.append(element("h3", original.name), element("p", technologies[change.technology] + " · " + policies[original.automation_policy]),
      element("p", "Работа " + number(original.processing_min) + " → " + number(after.processing_min) + " мин · Ожидание " +
        number(original.waiting_min) + " → " + number(after.waiting_min) + " мин"), element("p", change.rationale));
    for (const [field, label] of [["processing_assumption", "Допущение по работе"], ["waiting_assumption", "Допущение по ожиданию"], ["human_control", "Контроль"]]) {
      if (change[field]) section.append(line(label, change[field]));
    }
    report.append(section);
  }
}
