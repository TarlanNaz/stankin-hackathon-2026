import {$, element, number} from "./dom.js";

const key = "fivedegrees.batch-profile.v1";
const limits = {limit: "Лимит этапов", target: "Цель, мин на заявку", budget: "Бюджет, чел.-дн."};

export function initBatch(api) {
  const selector = $("batch-profile");
  const input = $("batch-files");
  let current = null, saved = null, archive = null, version = 0;
  try {
    const value = JSON.parse(localStorage.getItem(key));
    if (value?.version === 1 && Object.hasOwn(limits, value.mode)) saved = value;
  } catch { /* The current pilot remains available when storage is disabled. */ }
  selector.value = saved ? "saved" : "current";

  function refresh() {
    const profile = selector.value === "saved" ? saved : current;
    selector.querySelector('[value="saved"]').disabled = !saved;
    $("batch-upload").disabled = !profile;
    $("batch-save").disabled = !current;
    $("batch-forget").hidden = !saved;
    if (!profile) {
      $("batch-settings").textContent = "Задайте параметры пилота выше.";
      return;
    }
    const parts = [profile.objective === "cycle" ? "Полный цикл" : "Работа",
      limits[profile.mode] + " — " + number(profile.value)];
    if (profile.queue_risk?.failures) parts.push("очередей под риском — " + number(profile.queue_risk.failures));
    parts.push(profile.route ? "только маршрут " + profile.process_id : "для разных маршрутов");
    $("batch-settings").textContent = parts.join(" · ");
  }

  function clearResults() {
    version++;
    archive = null;
    $("batch-output").hidden = true;
    $("batch-status").textContent = "";
    $("batch-values").replaceChildren();
  }

  function showResult(result) {
    archive = result.archive;
    const errors = result.rows.filter(row => row.error).length;
    const repeats = result.rows.filter(row => row.duplicate_of).length;
    $("batch-status").textContent = "Файлов — " + result.rows.length + " · сценариев — " + result.scenario_count +
      (repeats ? " · повторов — " + repeats : "") + (errors ? " · ошибок — " + errors : "");
    $("batch-values").replaceChildren(...result.rows.map(row => {
      const tr = element("tr");
      const file = element("th", row.filename);
      file.scope = "row";
      const status = element("td", row.status);
      if (row.duplicate_of) status.append(element("small", "Повтор строки " + row.duplicate_of));
      if (row.error) status.append(element("small", row.error));
      tr.append(file, status, element("td", number(row.before)), element("td", number(row.after)));
      return tr;
    }));
    $("batch-output").hidden = false;
  }

  async function run(files) {
    clearResults();
    const request = version;
    const profile = selector.value === "saved" ? saved : current;
    if (!profile) return;
    try {
      if (files.length > 50) throw new Error("Выберите до 50 файлов за один запуск.");
      $("batch-status").textContent = "Проверяем файлы и собираем сценарии…";
      const items = [];
      let bytes = 0;
      for (const file of files) {
        if (request !== version) return;
        if (file.size > 2 * 1024 * 1024) { items.push({name: file.name, issue: "size"}); continue; }
        bytes += file.size;
        if (bytes > 8 * 1024 * 1024) throw new Error("Разделите файлы на пакеты до 8 МБ.");
        try { items.push({name: file.name, text: await file.text()}); }
        catch { items.push({name: file.name, issue: "read"}); }
      }
      if (request !== version) return;
      const result = await api("pilot-batch", {profile, files: items});
      if (request === version) showResult(result);
    } catch (error) {
      if (request === version) $("batch-status").textContent = error.message;
    }
  }

  selector.onchange = () => { clearResults(); refresh(); };
  $("batch-save").onclick = () => {
    if (!current) return;
    try {
      localStorage.setItem(key, JSON.stringify(current));
      saved = current;
      selector.value = "saved";
      clearResults();
      refresh();
      $("batch-status").textContent = "Профиль сохранён в этом браузере для следующих запусков.";
    } catch { $("batch-status").textContent = "Браузер запретил сохранить профиль. Доступен расчёт с текущими настройками."; }
  };
  $("batch-forget").onclick = () => {
    try {
      localStorage.removeItem(key);
      saved = null;
      selector.value = "current";
      clearResults();
      refresh();
    } catch { $("batch-status").textContent = "Браузер запретил изменить сохранённый профиль."; }
  };
  $("batch-upload").onclick = () => input.click();
  input.onchange = () => {
    const files = [...input.files];
    input.value = "";
    if (files.length) run(files);
  };
  $("batch-download").onclick = () => {
    if (!archive) return;
    const bytes = Uint8Array.from(atob(archive), c => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], {type: "application/zip"}));
    const link = element("a");
    link.href = url;
    link.download = "FiveDegrees-pilots.zip";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  };
  return {
    setCurrent(profile) {
      if (selector.value === "current" && current && profile !== current) clearResults();
      current = profile;
      refresh();
    },
    reset() { current = null; clearResults(); refresh(); $("batch-panel").open = false; }
  };
}
