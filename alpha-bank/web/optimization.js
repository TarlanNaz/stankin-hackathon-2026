import {$, element, number} from "./dom.js";

export function initOptimization(api, selectMeasures) {
  let process, plan, timer, version = 0;
  const value = $("pilot-value");
  const mode = $("pilot-mode");
  const objective = $("pilot-objective");

  function setValueMode() {
    const limited = mode.value === "limit";
    $("pilot-value-label").textContent = limited ? "Сколько этапов взять" : "Сокращение, мин на заявку";
    value.step = limited ? "1" : "any";
    if (limited) value.max = process.steps.length;
    else value.removeAttribute("max");
    value.value = limited ? "1" : "10";
  }

  function displayPlan(result) {
    const cycle = result.objective === "cycle";
    $("pilot-gain").textContent = number(result.gain_min);
    $("pilot-unit").textContent = cycle ? "мин цикла на заявку" : "мин работы на заявку";
    let explanation = "Выбрано этапов — " + result.stages.length + ".";
    if (result.maximum_gain_min === 0) explanation = "Доступные гипотезы не дают сокращения по этой цели.";
    else if (!result.reachable) explanation = "Цель выше расчётного предела. Показаны все меры, которые дают эффект.";
    else if (result.mode === "target") explanation = "Минимум этапов для выбранной цели — " + result.stages.length + ".";
    $("pilot-explanation").textContent = explanation + " Предел по всем мерам — " + number(result.maximum_gain_min) + " мин.";
    $("pilot-stages").replaceChildren(...result.stages.map(stage => {
      const row = element("li");
      const name = element("strong", stage.name);
      const contributions = [];
      if (stage.work_min) contributions.push(number(stage.work_min) + " мин работы");
      if (stage.wait_min) contributions.push(number(stage.wait_min) + " мин ожидания");
      row.append(name, element("span", contributions.join(" + ")));
      return row;
    }));
    $("pilot-choose").hidden = !result.selected.length;
    $("pilot-output").hidden = false;
    $("pilot-feedback").textContent = "";
  }

  function schedule(delay = 0) {
    if (!process) return;
    clearTimeout(timer);
    const current = ++version;
    plan = null;
    $("pilot-output").hidden = true;
    if (!value.validity.valid) {
      $("pilot-feedback").textContent = mode.value === "limit"
        ? "Введите целое число от 0 до " + process.steps.length + "." : "Введите неотрицательное число минут.";
      return;
    }
    $("pilot-feedback").textContent = "Считаем варианты…";
    timer = setTimeout(async () => {
      try {
        const result = await api("pilot", {process, mode: mode.value, objective: objective.value, value: value.valueAsNumber});
        if (current !== version) return;
        plan = result;
        displayPlan(result);
      } catch (error) {
        if (current === version) $("pilot-feedback").textContent = error.message;
      }
    }, delay);
  }

  mode.onchange = () => { setValueMode(); schedule(); };
  objective.onchange = () => schedule();
  value.oninput = () => schedule(160);
  $("pilot-form").onsubmit = event => { event.preventDefault(); schedule(); };
  $("pilot-choose").onclick = () => { if (plan) selectMeasures(plan.selected); };

  const resetChecks = initCheckOrder(api);
  return {
    reset(p) {
      process = p;
      plan = null;
      version++;
      clearTimeout(timer);
      mode.value = "limit";
      objective.value = "cycle";
      setValueMode();
      $("pilot-output").hidden = true;
      $("pilot-feedback").textContent = "";
      resetChecks();
    },
    show() { if (!plan) schedule(); }
  };
}

function difference(before, after, unit) {
  const change = before - after;
  if (!change) return "без изменения";
  return (change > 0 ? "меньше" : "больше") + " на " + number(Math.abs(change)) + " " + unit;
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
    $("checks-effect").textContent = "Порядок по числу вызовов — " + difference(original.calls, fewest.calls, "выз.") +
      ". Порядок по времени — " + difference(original.duration_ms / 1000, fastest.duration_ms / 1000, "с") + ".";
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
