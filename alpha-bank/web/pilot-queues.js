import {$, element, number} from "./dom.js";

export function initQueueSettings(api, onChange) {
  const panel = $("pilot-risk");
  const failures = $("queue-failures");
  const fields = new Map();
  let process, evidence, version = 0;

  function reset(p, report, saved = {}) {
    process = p;
    version++;
    evidence = null;
    fields.clear();
    panel.open = false;
    $("queue-evidence").open = false;
    $("queue-output").hidden = true;
    $("queue-status").textContent = "";
    $("queue-bounds").replaceChildren();
    for (const finding of report.findings) {
      const h = finding.measures.map(m => m.hypothesis).find(h => h?.field === "waiting_min" && h.before_min > h.after_min);
      if (!h) continue;
      const cap = Number((h.before_min - h.after_min).toPrecision(14));
      const row = element("fieldset", undefined, "queue-row");
      row.append(element("legend", finding.step_name));
      const limits = {};
      for (const [key, name, fallback] of [["low", "Минимум", 0], ["high", "Максимум", cap]]) {
        const label = element("label", name);
        const input = element("input");
        Object.assign(input, {type: "number", min: "0", max: String(cap), step: "any", placeholder: String(fallback)});
        input.dataset.bound = key;
        input.dataset.stepId = finding.step_id;
        const prior = saved?.bounds?.[finding.step_id]?.[key];
        if (typeof prior === "string") input.value = prior;
        input.oninput = () => onChange(160);
        limits[key] = input;
        label.append(input);
        row.append(label);
      }
      fields.set(finding.step_id, limits);
      $("queue-bounds").append(row);
    }
    failures.max = fields.size;
    failures.value = typeof saved?.failures === "string" ? saved.failures : "0";
    $("queue-example").hidden = p.process_id !== "P002" || !fields.has("s4");
  }

  function forObjective(objective) {
    panel.hidden = !fields.size || objective !== "cycle";
    $("queue-adopt").disabled = objective !== "cycle";
    $("queue-adopt").title = objective === "cycle" ? "" : "Выберите цель «Полный цикл» для применения границ ожидания.";
  }

  function settings() {
    if (panel.hidden) return {};
    if (!failures.validity.valid) throw new Error("Укажите целое число очередей от 0 до " + failures.max + ".");
    const bounds = {};
    for (const [sid, {low, high}] of fields) {
      if (!low.validity.valid || !high.validity.valid ||
          (low.valueAsNumber || 0) > (high.value === "" ? Number(high.placeholder) : high.valueAsNumber)) {
        throw new Error("Проверьте границы сокращения очереди. Минимум и максимум должны лежать между 0 и исходной гипотезой.");
      }
      const limit = {};
      if (low.value !== "") limit.low = low.valueAsNumber;
      if (high.value !== "") limit.high = high.valueAsNumber;
      if (Object.keys(limit).length) bounds[sid] = limit;
    }
    return {failures: failures.valueAsNumber, bounds};
  }

  function snapshot() {
    return {failures: failures.value, bounds: Object.fromEntries([...fields].map(([sid, {low, high}]) =>
      [sid, {low: low.value, high: high.value}]))};
  }

  async function load(label, read) {
    const current = ++version;
    const opened = process;
    evidence = null;
    $("queue-output").hidden = true;
    $("queue-status").textContent = "Проверяем интервалы…";
    try {
      const log = await read();
      if (current !== version) return;
      const result = await api("queue-events", {process: opened, log});
      if (current !== version) return;
      evidence = result;
      $("queue-source").textContent = label;
      $("queue-values").replaceChildren(...result.stages.map(stage => {
        const row = element("tr");
        const heading = element("th", stage.name);
        heading.scope = "row";
        row.append(heading, ...[stage.count, stage.mean_wait, stage.mean_blocked, stage.mean_available, stage.p90_available]
          .map(value => element("td", number(value))));
        return row;
      }));
      $("queue-adopt").hidden = !Object.keys(result.caps).length;
      $("queue-status").textContent = "Наблюдений — " + number(result.observations) + ".";
      $("queue-output").hidden = false;
    } catch (error) {
      if (current === version) $("queue-status").textContent = error.message;
    }
  }

  $("queue-adopt").onclick = () => {
    if (!evidence) return;
    const entries = Object.entries(evidence.caps);
    if (entries.some(([sid, cap]) => (fields.get(sid).low.valueAsNumber || 0) > cap)) {
      panel.open = true;
      $("queue-status").textContent = "Заданный минимум превышает предел из журнала. Уточните минимум в разделе «Риск очередей».";
      return;
    }
    for (const [sid, cap] of entries) {
      const input = fields.get(sid).high;
      input.value = input.value !== "" && input.validity.valid ? Math.min(input.valueAsNumber, cap) : cap;
    }
    $("queue-status").textContent = "Пределы из журнала применены к плану пилота.";
    $("queue-adopt").hidden = true;
    onChange();
  };
  failures.oninput = () => onChange(160);
  $("queue-example").onclick = () => load("Учебный журнал P002", async () => {
    const response = await fetch("/demo/queue-events-P002.json");
    if (!response.ok) throw new Error("Не удалось открыть журнал.");
    return response.text();
  });
  const fileInput = $("queue-file");
  $("queue-upload").onclick = () => fileInput.click();
  fileInput.onchange = () => {
    const file = fileInput.files[0];
    fileInput.value = "";
    if (file) load(file.name, async () => {
      if (file.size > 2 * 1024 * 1024) throw new Error("Файл превышает лимит 2 МБ.");
      return file.text();
    });
  };
  return {reset, forObjective, settings, snapshot};
}
