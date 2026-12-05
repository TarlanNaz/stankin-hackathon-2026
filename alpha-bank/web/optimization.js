import {$, element, number} from "./dom.js";

import {initQueueSettings} from "./pilot-queues.js";
import {initBatch} from "./pilot-batch.js";

export function initOptimization(api, selectMeasures, openScenario) {
  let process, report, plan, timer, version = 0;
  const estimates = new Map();
  const value = $("pilot-value");
  const mode = $("pilot-mode");
  const objective = $("pilot-objective");
  const queues = initQueueSettings(api, schedule);
  const batch = initBatch(api);

  function setValueMode() {
    const limited = mode.value === "limit";
    const budget = mode.value === "budget";
    $("pilot-value-label").textContent = budget ? "Бюджет, чел.-дн." : limited ? "Сколько этапов взять" : "Сокращение, мин на заявку";
    value.step = mode.value === "target" ? "any" : "1";
    if (limited || budget) value.max = limited ? process.steps.length : 365;
    else value.removeAttribute("max");
    value.value = limited ? "1" : "10";
    renderEfforts();
  }

  function renderEfforts() {
    const budget = mode.value === "budget";
    $("pilot-effort-panel").hidden = !budget;
    const fields = $("pilot-efforts");
    fields.replaceChildren();
    if (!budget) return;
    for (const finding of report.findings) {
      const relevant = finding.measures.some(({hypothesis: h}) =>
        h && h.after_min < h.before_min && (objective.value === "cycle" || h.field === "processing_min"));
      if (!relevant) continue;
      const label = element("label", finding.step_name);
      const input = element("input");
      input.type = "number";
      input.min = "0";
      input.step = "1";
      input.required = true;
      input.dataset.stepId = finding.step_id;
      const key = JSON.stringify([objective.value, finding.step_id]);
      input.value = estimates.get(key) || "";
      input.oninput = () => { estimates.set(key, input.value); schedule(160); };
      label.append(input);
      fields.append(label);
    }
    $("pilot-effort-panel").hidden = !fields.children.length;
  }

  function displayPlan(result, custom) {
    batch.setCurrent(result.profile);
    const cycle = result.objective === "cycle";
    $("pilot-gain").textContent = number(result.gain_min);
    $("pilot-unit").textContent = cycle ? "мин цикла на заявку" : "мин работы на заявку";
    let explanation = "Выбрано этапов — " + result.stages.length + ".";
    if (result.maximum_gain_min === 0) explanation = "Доступные гипотезы не дают сокращения по этой цели.";
    else if (!result.reachable) explanation = "Цель выше расчётного предела. Показан наибольший достижимый эффект.";
    else if (result.mode === "target") explanation = "Минимум этапов для выбранной цели — " + result.stages.length + ".";
    else if (result.mode === "budget") explanation = "Оценка внедрения — " + number(result.spent_days) + " из " + number(result.value) + " чел.-дн.";
    $("pilot-explanation").textContent = explanation + " Предел по всем мерам — " + number(result.maximum_gain_min) + " мин.";
    const range = $("pilot-range");
    range.hidden = !result.queue_failures;
    range.textContent = "При полном эффекте выбранных мер — " + number(result.nominal_gain_min) +
      " мин. Расчёт выше допускает срыв ожиданий по очередям: до " + result.queue_failures + ".";
    const tip = result.threshold;
    $("pilot-threshold").hidden = !tip;
    if (tip) $("pilot-threshold").textContent = "Чтобы опередить экономию на работе этапа «" + tip.alternative +
      "», на этапе «" + tip.step + "» нужно сократить очередь больше чем на " + number(tip.minutes) + " мин из " +
      number(tip.baseline_wait) + " (" + number(tip.percent) + "%).";
    $("pilot-stages").replaceChildren(...result.stages.map(stage => {
      const row = element("li");
      const name = element("strong", stage.name);
      const contributions = [];
      if (stage.work_min) contributions.push(number(stage.work_min) + " мин работы");
      if (stage.wait_min || stage.adverse) contributions.push(number(stage.wait_min) + " мин ожидания" + (stage.adverse ? " · минимум" : ""));
      const effort = stage.effort_days == null ? "" : " · " + number(stage.effort_days) + " чел.-дн.";
      row.append(name, element("span", contributions.join(" + ") + effort));
      return row;
    }));
    $("pilot-choose").hidden = !result.selected.length || custom;
    $("pilot-open").hidden = !result.selected.length;
    $("pilot-output").hidden = false;
    $("pilot-feedback").textContent = "";
  }

  function schedule(delay = 0) {
    if (!process) return;
    clearTimeout(timer);
    const current = ++version;
    plan = null;
    batch.setCurrent(null);
    $("pilot-output").hidden = true;
    if (!value.validity.valid) {
      $("pilot-feedback").textContent = mode.value === "target" ? "Введите неотрицательное число минут." :
        "Введите целое число от 0 до " + value.max + ".";
      return;
    }
    const fields = [...$("pilot-efforts").querySelectorAll("input")];
    if (fields.some(input => !input.validity.valid)) {
      $("pilot-feedback").textContent = "Укажите оценку каждого этапа в целых человеко-днях. Ноль означает, что ресурс уже выделен.";
      return;
    }
    let risk;
    try {
      risk = queues.settings();
    } catch (error) {
      $("pilot-feedback").textContent = error.message;
      return;
    }
    const custom = Boolean(risk.failures || Object.keys(risk.bounds || {}).length);
    const efforts = Object.fromEntries(fields.map(input => [input.dataset.stepId, input.valueAsNumber]));
    $("pilot-feedback").textContent = "Считаем варианты…";
    timer = setTimeout(async () => {
      try {
        const result = await api("pilot", {process, mode: mode.value, objective: objective.value, value: value.valueAsNumber, efforts, queue_risk: risk});
        if (current !== version) return;
        plan = result;
        displayPlan(result, custom);
      } catch (error) {
        if (current === version) $("pilot-feedback").textContent = error.message;
      }
    }, delay);
  }

  mode.onchange = () => { if (process) { setValueMode(); schedule(); } };
  objective.onchange = () => { if (process) { queues.forObjective(objective.value); renderEfforts(); schedule(); } };
  value.oninput = () => schedule(160);
  $("pilot-form").onsubmit = event => { event.preventDefault(); schedule(); };
  $("pilot-choose").onclick = () => { if (plan) selectMeasures(plan.selected); };

  $("pilot-open").onclick = () => { if (plan) openScenario(plan); };

  const resetChecks = initCheckOrder(api);
  return {
    reset(p, findings, saved = {}) {
      process = p;
      report = findings;
      estimates.clear();
      plan = null;
      version++;
      clearTimeout(timer);
      mode.value = ["limit", "target", "budget"].includes(saved?.mode) ? saved.mode : "limit";
      objective.value = saved?.objective === "work" ? "work" : "cycle";
      if (Array.isArray(saved?.estimates)) {
        for (const pair of saved.estimates) {
          if (Array.isArray(pair) && pair.length === 2 && pair.every(s => typeof s === "string")) estimates.set(...pair);
        }
      }
      queues.reset(p, findings, saved?.queues);
      queues.forObjective(objective.value);
      setValueMode();
      if (typeof saved?.value === "string") value.value = saved.value;
      $("pilot-output").hidden = true;
      $("pilot-feedback").textContent = "";
      resetChecks();
      batch.reset();
    },
    show() { if (!plan) schedule(); },
    snapshot() {
      return {mode: mode.value, objective: objective.value, value: value.value,
        estimates: [...estimates], queues: queues.snapshot()};
    }
  };
}

function difference(before, after, unit) {
  const change = before - after;
  if (!change) return "без изменения";
  return (change > 0 ? "сократилось" : "выросло") + " на " + number(Math.abs(change)) + unit;
}

function initCheckOrder(api) {
  let result, version = 0;
  const selector = $("checks-sample");
  const labels = {original: "Исходный", fewest: "По числу вызовов", fastest: "По времени"};

  function render() {
    const sample = result.samples[selector.value];
    $("checks-summary").textContent = "Заявок — " + number(sample.cases) + ". Прошли все проверки при каждом порядке — " + number(sample.passed) + ".";
    $("checks-values").replaceChildren(...Object.entries(labels).map(([key, title]) => {
      const plan = sample.plans[key];
      const row = element("tr");
      const name = element("th");
      name.scope = "row";
      name.append(element("strong", title), element("small", result.orders[key].map(i => result.names[i]).join(" → ")));
      row.append(name, element("td", number(plan.calls)), element("td", number(plan.duration_ms / 1000)));
      return row;
    }));
    const {original, fewest, fastest} = sample.plans;
    $("checks-effect").textContent = "Число вызовов " + difference(original.calls, fewest.calls, "") +
      ". При выборе по длительности время " + difference(original.duration_ms / 1000, fastest.duration_ms / 1000, " с") + ".";
  }

  async function loadProfile(label, read) {
    const current = ++version;
    result = null;
    $("checks-output").hidden = true;
    $("checks-status").textContent = "Подбираем порядок…";
    try {
      const profile = await read();
      const evaluated = await api("check-order", {profile});
      if (current !== version) return;
      result = evaluated;
      const control = Boolean(result.samples.holdout);
      $("checks-sample-label").hidden = !control;
      selector.value = control ? "holdout" : "train";
      $("checks-source").textContent = label;
      $("checks-status").textContent = control ? "Порядки выбраны на первой выборке. Контрольная используется для проверки." : "Подбор и сравнение выполнены на одной выборке.";
      render();
      $("checks-output").hidden = false;
    } catch (error) {
      if (current === version) $("checks-status").textContent = error.message;
    }
  }

  selector.onchange = render;
  $("checks-example").onclick = () => loadProfile("Учебный пример", async () => {
    const response = await fetch("/demo/check-outcomes.json");
    if (!response.ok) throw new Error("Не удалось открыть учебную выборку.");
    return response.text();
  });
  const fileInput = $("checks-file");
  $("checks-upload").onclick = () => fileInput.click();
  fileInput.onchange = () => {
    const file = fileInput.files[0];
    fileInput.value = "";
    if (file) loadProfile(file.name, async () => {
      if (file.size > 2 * 1024 * 1024) throw new Error("Файл превышает лимит 2 МБ.");
      return file.text();
    });
  };
  return () => {
    version++;
    result = null;
    $("checks-panel").open = false;
    $("checks-output").hidden = true;
    $("checks-status").textContent = "";
  };
}
