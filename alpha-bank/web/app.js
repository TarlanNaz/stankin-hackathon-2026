import {$, addIcons, element, icon, number} from "./dom.js";
import {drawMap, drawFindings, drawComparison, drawVariant, preparePrintReport} from "./views.js";
import {editStep} from "./editor.js";
import {initOptimization} from "./optimization.js";

const state = {process: null, report: null, result: null, stepId: null, mode: "as_is", tab: "map", selected: new Set(), variant: null};
let busy = false;
addIcons();
const sessionKey = "fivedegrees.process.v1";

function saveSession() {
  if (!state.result) return;
  const {process, mode, tab, stepId, selected, result, variant} = state;
  try {
    sessionStorage.setItem(sessionKey, JSON.stringify({
      process, scenario: result.scenario, mode, tab, stepId, selected: [...selected],
      variant: variant && {label: variant.label, scenario: variant.scenario}, pilot: optimization.snapshot()
    }));
    $("storage-warning").hidden = true;
  } catch {
    try { sessionStorage.removeItem(sessionKey); } catch { /* Storage is disabled. */ }
    $("storage-warning").hidden = false;
  }
}

async function api(action, payload, format = "json") {
  const response = await fetch("/api/" + action, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  });
  if (!response.ok) {
    const result = await response.json();
    const error = new Error(result.error || "Не удалось выполнить расчёт.");
    error.status = response.status;
    throw error;
  }
  return format === "blob" ? response.blob() : response.json();
}

async function exampleFile(name) {
  const response = await fetch("/examples/" + name + ".json");
  if (!response.ok) throw new Error("Не удалось открыть пример.");
  return response.text();
}

let statusTimer;
function setStatus(message) {
  clearTimeout(statusTimer);
  $("status").textContent = message;
  if (message) statusTimer = setTimeout(() => { $("status").textContent = ""; }, 5500);
}

async function run(action) {
  if (busy) return;
  busy = true;
  $("error").hidden = true;
  setStatus("");
  try {
    await action();
  } catch (error) {
    $("error").textContent = error.message;
    $("error").hidden = false;
    $("error").scrollIntoView({block: "nearest"});
  } finally {
    busy = false;
  }
}

const optimization = initOptimization(api, selected => {
  state.selected = new Set(selected.map(m => JSON.stringify([m.step_id, m.technology])));
  renderFindings();
  showTab("findings");
  $("apply-selected").focus();
  saveSession();
}, plan => {
  if (!replaceOK(true)) return;
  run(async () => {
    const scenario = {...plan.scenario, comparison_context: state.result.scenario.comparison_context || {}};
    const result = await api("compare", {process: state.process, scenario});
    state.result = result;
    state.mode = "to_be";
    state.selected = new Set(plan.selected.map(m => JSON.stringify([m.step_id, m.technology])));
    showTab("compare");
    renderFindings();
    renderResult();
    setStatus("Пилот открыт. Допущения сохранены в сценарии.");
  });
});

function showTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".tab-panel").forEach(panel => panel.hidden = panel.id !== tab);
  document.querySelectorAll("[data-tab]").forEach(b => {
    if (b.dataset.tab === tab) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (tab === "optimize") optimization.show();
}

function renderMap() {
  drawMap(state, (id) => {
    state.stepId = id;
    renderMap();
    $("route").querySelector('[aria-pressed="true"]').focus({preventScroll: true});
    if (matchMedia("(max-width: 760px)").matches) {
      $("inspector").focus({preventScroll: true});
      $("inspector").scrollIntoView({block: "start"});
    }
  }, openEditor);
}

function renderResult() {
  drawComparison(state.process, state.result, id => {
    state.stepId = id;
    state.mode = "to_be";
    showTab("map");
    renderMap();
    $("inspector").focus({preventScroll: true});
    $("inspector").scrollIntoView({block: "nearest"});
    saveSession();
  });
  drawVariant(state.variant, state.result.to_be);
  renderMap();
  saveSession();
}

function updateSelection() {
  const count = state.selected.size;
  const total = state.report.findings.reduce((n, f) => n + f.measures.length, 0);
  $("apply-selected").disabled = count === 0;
  $("selection-count").textContent = "Выбрано " + count + " / " + total;
  $("select-all").textContent = count === total ? "Снять выбор" : "Выбрать все";
}

function renderFindings() {
  drawFindings(state.process, state.report, state.selected, (key, checked) => {
    if (checked) state.selected.add(key);
    else state.selected.delete(key);
    updateSelection();
  });
  updateSelection();
}

async function loadProcess(raw, saved = {}) {
  const data = await api("open", {process: raw, scenario: saved.scenario});
  let variant = null;
  if (saved.variant?.scenario && typeof saved.variant.label === "string") {
    try {
      const other = await api("compare", {process: data.process, scenario: saved.variant.scenario});
      variant = {label: saved.variant.label.slice(0, 64), scenario: other.scenario, metrics: other.to_be};
    } catch (error) {
      if (error.status !== 400 && error.status !== 413) throw error;
    }
  }
  $("contributions").open = false;
  $("variant-panel").open = Boolean(variant);
  $("variant-label").value = "";
  const steps = data.process.steps;
  const keys = new Set(data.report.findings.flatMap(f => f.measures.map(m => JSON.stringify([f.step_id, m.technology]))));
  Object.assign(state, {variant, process: data.process, report: data.report, result: data.comparison,
    mode: saved.mode === "to_be" ? "to_be" : "as_is",
    stepId: steps.some(s => s.step_id === saved.stepId) ? saved.stepId : steps[0].step_id,
    selected: new Set(Array.isArray(saved.selected) ? saved.selected.filter(key => keys.has(key)) : []),
    exampleScenario: data.example_scenario});
  const p = state.process;
  $("title").textContent = p.name;
  $("description").textContent = p.description || "";
  $("process-info").hidden = !p.description;
  $("process-info").open = false;
  $("process-id").textContent = p.process_id;
  $("size").textContent = "Этапов: " + p.steps.length + " · Связей: " + p.steps.reduce((n, s) => n + s.next_steps.length, 0);
  $("findings-count").textContent = data.report.findings.length;
  $("reference").hidden = !state.exampleScenario;
  renderExamples(data.examples, data.current_example);
  optimization.reset(p, data.report, saved.pilot);
  showTab(["map", "findings", "compare", "optimize"].includes(saved.tab) ? saved.tab : "map");
  renderFindings();
  renderResult();
}

function replaceOK(keepContext = false) {
  const s = state.result?.scenario;
  return !s || (!s.step_overrides.length && (keepContext || !Object.keys(s.comparison_context || {}).length)) ||
    window.confirm("Заменить текущий сценарий? Его можно сохранить кнопкой «Скачать JSON».");
}

async function recalculate(scenario) {
  const result = await api("compare", {process: state.process, scenario});
  state.result = result;
  renderResult();
}

function openEditor(id) {
  const step = state.process.steps.find(x => x.step_id === id);
  const old = state.result.scenario.step_overrides.find(x => x.step_id === id) || {};
  editStep(step, old, async edit => {
    const current = state.result.scenario;
    const overrides = current.step_overrides.filter(o => o.step_id !== id);
    if (edit) overrides.push(edit);
    await recalculate({...current, step_overrides: overrides});
    state.mode = "to_be";
    renderMap();
    setStatus(edit ? "Параметры этапа сохранены." : "Исходные параметры этапа восстановлены.");
  });
}

document.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => showTab(b.dataset.tab));
document.querySelectorAll("[data-mode]").forEach(b => b.onclick = () => {
  if (!state.process) return;
  state.mode = b.dataset.mode;
  renderMap();
});
function renderExamples(examples, current) {
  $("sample-options").replaceChildren(...examples.map(sample => {
    const row = element("button", undefined, "sample-option");
    row.type = "button";
    row.dataset.sample = sample.file;
    const label = element("span", undefined, "sample-label");
    label.append(element("strong", sample.name), element("small", `Этапов — ${sample.step_count} · Цикл ${number(sample.cycle_minutes)} мин`));
    row.append(element("span", sample.id, "sample-code"), label);
    if (sample.file === current) {
      row.setAttribute("aria-current", "true");
      row.append(icon("check"));
    }
    row.onclick = () => {
      closeExamples(true);
      if (replaceOK()) run(async () => loadProcess(await exampleFile(sample.file)));
    };
    return row;
  }));
  $("example").disabled = examples.length === 0;
}

function closeExamples(returnFocus = false) {
  $("sample-menu").hidden = true;
  $("example").setAttribute("aria-expanded", "false");
  if (returnFocus) $("example").focus({preventScroll: true});
}

function openExamples() {
  $("sample-menu").hidden = false;
  $("example").setAttribute("aria-expanded", "true");
  const options = $("sample-options");
  (options.querySelector('[aria-current="true"]') || options.firstElementChild)?.focus({preventScroll: true});
}

$("example").onclick = () => $("sample-menu").hidden ? openExamples() : closeExamples(true);
$("sample-picker").addEventListener("keydown", event => {
  if (event.key === "Escape" && !$("sample-menu").hidden) {
    event.preventDefault();
    closeExamples(true);
    return;
  }
  if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  if ($("sample-menu").hidden) {
    openExamples();
    if (event.key === "ArrowDown" || event.key === "ArrowUp") return;
  }
  const options = Array.from($("sample-options").children);
  const index = options.indexOf(document.activeElement);
  if (!options.length) return;
  if (event.key === "Home") options[0].focus();
  else if (event.key === "End") options[options.length - 1].focus();
  else options[(index + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length].focus();
});
$("sample-picker").addEventListener("focusout", event => {
  if (!$("sample-picker").contains(event.relatedTarget)) closeExamples();
});
document.addEventListener("pointerdown", event => {
  if (!$("sample-menu").hidden && !$("sample-picker").contains(event.target)) closeExamples();
});

function upload(trigger, field, onFile) {
  $(trigger).onclick = () => $(field).click();
  $(field).onchange = e => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file || !replaceOK()) return;
    run(async () => {
      if (file.size > 2 * 1024 * 1024) throw new Error("Файл превышает лимит 2 МБ.");
      await onFile(await file.text());
    });
  };
}

upload("open-process", "process-file", loadProcess);
upload("open-scenario", "scenario-file", async raw => {
  await recalculate(raw);
  setStatus("Сценарий загружен.");
});
$("reference").onclick = () => {
  if (replaceOK()) run(async () => {
    await recalculate(await exampleFile(state.exampleScenario));
    setStatus("Применены учебные допущения организаторов.");
  });
};
$("reset").onclick = () => {
  if (replaceOK()) run(async () => {
    await recalculate(null);
    state.selected.clear();
    renderFindings();
    setStatus("Восстановлены исходные времена, объём и ставка.");
  });
};
$("context-form").onsubmit = e => {
  e.preventDefault();
  run(async () => {
    await recalculate({...state.result.scenario, comparison_context: {
      monthly_volume: $("volume").valueAsNumber, hourly_cost_rub: $("rate").valueAsNumber
    }});
    setStatus("Обе колонки пересчитаны.");
  });
};
$("reset-context").onclick = () => run(async () => {
  const scenario = {...state.result.scenario};
  delete scenario.comparison_context;
  await recalculate(scenario);
  setStatus("Исходные объём и ставка восстановлены.");
});
$("select-all").onclick = () => {
  const all = state.report.findings.flatMap(f => f.measures.map(m => JSON.stringify([f.step_id, m.technology])));
  state.selected = new Set(state.selected.size === all.length ? [] : all);
  renderFindings();
};
$("apply-selected").onclick = () => {
  if (!replaceOK()) return;
  run(async () => {
    const selected = Array.from(state.selected, key => {
      const [step_id, technology] = JSON.parse(key);
      return {step_id, technology};
    });
    state.result = await api("propose", {process: state.process, selected,
      comparison_context: state.result.scenario.comparison_context || {}});
    state.mode = "to_be";
    renderResult();
    showTab("compare");
    setStatus("Сценарий собран из выбранных мер.");
  });
};
function downloadFile(blob, name) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name.replace(/[^\p{L}\p{N}_.-]/gu, "_");
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
$("export").onclick = () => {
  const s = state.result.scenario;
  downloadFile(new Blob([JSON.stringify(s, null, 2) + "\n"], {type: "application/json"}),
    state.process.process_id + "-" + s.scenario_id + ".json");
  setStatus("JSON сценария подготовлен к скачиванию.");
};
$("defense-deck").onclick = () => run(async () => {
  const {process, result} = state;
  const file = await api("defense-deck", {process, scenario: result.scenario}, "blob");
  downloadFile(file, "FiveDegrees-" + process.process_id + ".pptx");
  setStatus("В презентацию добавлен слайд с текущим расчётом.");
});
$("pin-variant").onclick = () => {
  const {scenario, to_be} = state.result;
  const label = ($("variant-label").value.trim() || scenario.name).slice(0, 64);
  if (state.variant && !window.confirm("Заменить вариант «" + state.variant.label + "» текущим?")) return;
  state.variant = {label, scenario, metrics: to_be};
  drawVariant(state.variant, to_be);
  $("variant-label").value = "";
  saveSession();
};
$("clear-variant").onclick = () => {
  state.variant = null;
  drawVariant(null, state.result.to_be);
  saveSession();
};
$("print").onclick = () => window.print();
window.addEventListener("beforeprint", () => {
  if (state.result) preparePrintReport(state.process, state.result, state.variant);
});
window.addEventListener("afterprint", () => $("print-report").replaceChildren());
window.addEventListener("pagehide", saveSession);
run(async () => {
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(sessionKey)); } catch { /* Start with the sample. */ }
  if (saved?.process) {
    try {
      await loadProcess(saved.process, saved);
      return;
    } catch (error) {
      if (error.status !== 400 && error.status !== 413) throw error;
    }
  }
  await loadProcess(await exampleFile("P001"));
});
