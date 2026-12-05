import {$, element, number, policies, technologies} from "./dom.js";

const dialog = $("edit-dialog");
const form = $("edit-form");
const fields = [["processing", "Работа"], ["waiting", "Ожидание"]];
const controls = new Map();
let activeStep;
let save;

function labeled(name, input) {
  const label = element("label", name);
  label.append(input);
  return label;
}

for (const [key, name] of fields) {
  const box = element("fieldset");
  const legend = element("legend", name);
  const mode = element("select");
  for (const [value, text] of [["", "Оставить исходное"], ["min", "Задать в минутах"], ["factor", "Коэффициент к As-Is"]]) {
    mode.add(new Option(text, value));
  }
  const value = element("input");
  value.type = "number";
  value.min = "0";
  value.step = "any";
  const why = element("textarea");
  why.rows = 2;
  const valueLabel = labeled("Значение", value);
  const caption = valueLabel.firstChild;
  const whyLabel = labeled("Допущение", why);
  mode.onchange = () => {
    const manualWork = key === "processing" && activeStep?.automation_policy === "manual_only";
    const original = activeStep?.processing_min || 0;
    value.min = manualWork && original > 0 ? (mode.value === "factor" ? 1 : original) : 0;
    caption.textContent = mode.value === "factor" ? "Коэффициент к As-Is" : "Минуты на заявку";
    value.required = why.required = Boolean(mode.value);
    valueLabel.hidden = whyLabel.hidden = !mode.value;
  };
  box.append(legend, labeled("Способ задания", mode), valueLabel, whyLabel);
  $("time-fields").append(box);
  controls.set(key, {mode, value, why, legend});
}

export function editStep(step, override, onSave) {
  save = onSave;
  activeStep = step;
  $("edit-name").textContent = step.name;
  $("edit-policy").textContent = step.role + " · " + policies[step.automation_policy];
  $("edit-error").hidden = true;
  const tech = $("edit-tech");
  tech.replaceChildren();
  for (const [key, label] of Object.entries(technologies)) {
    if (step.automation_policy !== "manual_only" || ["manual", "none"].includes(key)) tech.add(new Option(label, key));
  }
  tech.value = override.technology || (step.automation_policy === "manual_only" ? "manual" : "none");
  $("edit-why").value = override.rationale || "";
  $("edit-human").value = override.human_control || "";
  const review = $("edit-review");
  review.open = Boolean(override.human_control);
  tech.onchange = () => {
    $("edit-human").required = tech.value === "ocr_llm_human_review" ||
      (step.automation_policy === "human_review" && !["none", "manual"].includes(tech.value));
    if ($("edit-human").required) review.open = true;
  };
  $("edit-human").oninvalid = () => { review.open = true; };
  tech.onchange();
  for (const [key, name] of fields) {
    const {mode, value, why, legend} = controls.get(key);
    legend.textContent = name + " · As-Is " + number(step[key + "_min"]) + " мин";
    mode.value = key + "_min" in override ? "min" : key + "_factor" in override ? "factor" : "";
    value.value = override[key + "_" + mode.value] ?? "";
    why.value = override[key + "_assumption"] || "";
    mode.onchange();
  }
  dialog.showModal();
}

async function commit(override) {
  const buttons = form.querySelectorAll("button");
  buttons.forEach(b => b.disabled = true);
  try {
    await save(override);
    dialog.close();
  } catch (error) {
    $("edit-error").textContent = error.message;
    $("edit-error").hidden = false;
  } finally {
    buttons.forEach(b => b.disabled = false);
  }
}

form.onsubmit = event => {
  event.preventDefault();
  const edit = {step_id: activeStep.step_id, technology: $("edit-tech").value, rationale: $("edit-why").value.trim()};
  const human = $("edit-human").value.trim();
  if (human) edit.human_control = human;
  for (const [key] of fields) {
    const {mode, value, why} = controls.get(key);
    if (mode.value) {
      edit[key + "_" + mode.value] = value.valueAsNumber;
      edit[key + "_assumption"] = why.value.trim();
    }
  }
  commit(edit);
};
$("clear-step").onclick = () => commit(null);
$("close-edit").onclick = () => dialog.close();
