const assert = require("node:assert/strict");
const path = require("node:path");
const { firefox } = require("playwright");

const base = process.argv[2] || "http://127.0.0.1:8000";
const example = name => path.join(__dirname, "..", "examples", name + ".json");

async function check(page) {
  const ui = id => page.locator("#" + id);
  const tab = name => page.locator('[data-tab="' + name + '"]').click();
  const waitText = (locator, text) => locator.filter({ hasText: text }).waitFor();
  await page.goto(base);
  await waitText(ui("process-id"), "P001");
  await page.locator(".stage").nth(4).click();
  await ui("inspector").getByRole("button").click();
  const work = ui("time-fields").locator("fieldset").first();
  await work.locator("select").selectOption("factor");
  await work.locator("input").fill("0.5");
  assert.equal(await work.locator("input").evaluate(input => input.validity.rangeUnderflow), true);
  await ui("close-edit").click();
  await page.locator(".stage").nth(1).click();
  await ui("inspector").getByRole("button").click();
  await ui("edit-tech").selectOption("ocr_llm_human_review");
  assert.equal(await ui("edit-review").getAttribute("open"), "");
  assert.equal(await ui("edit-human").evaluate(input => input.required), true);
  await ui("close-edit").click();
  await tab("findings");
  const measure = page.locator(".measure").first();
  assert.equal(await ui("apply-selected").isDisabled(), true);
  await measure.locator("summary").click();
  await waitText(measure.locator(".evidence-body"), "Риск");
  await measure.getByRole("checkbox").check();
  await waitText(ui("selection-count"), "Выбрано 1");
  await ui("apply-selected").click();
  await waitText(ui("status"), "Сценарий собран");
  assert.equal(await ui("compare").isVisible(), true);
  await tab("compare");
  await ui("reference").click();
  await waitText(ui("effect"), /520\s*000/);
  await waitText(ui("cycle-bars"), "248 мин");
  await ui("contributions").locator("summary").click();
  assert.deepEqual(await ui("contribution-total").locator("td").allTextContents(), ["+26", "+39", "+65"]);
  const documents = ui("contribution-values").locator("tr").first();
  assert.deepEqual(await documents.locator("td").allTextContents(), ["+10", "+15", "+25"]);
  await documents.getByRole("button").click();
  await waitText(ui("inspector"), "Проверка комплекта документов");
  await waitText(ui("inspector"), "Было 18 мин");
  assert.equal(await page.locator('[data-mode="to_be"]').getAttribute("aria-pressed"), "true");
  await tab("compare");
  await ui("realized").focus();
  await ui("realized").press("Home");
  await waitText(ui("stress-result"), "287 мин");
  await ui("realized").press("End");
  await waitText(ui("stress-result"), "248 мин");
  await ui("variant-panel").locator("summary").click();
  await ui("variant-label").fill("Контроль");
  await ui("pin-variant").click();
  await waitText(ui("variant-title"), "Контроль");
  await page.emulateMedia({ media: "print" });
  await page.evaluate(() => dispatchEvent(new Event("beforeprint")));
  await waitText(ui("print-report"), "Контроль");
  await waitText(ui("print-report"), "Допущение по ожиданию");
  await waitText(ui("print-report"), /520\s*000/);
  assert.equal(await ui("print-report").isVisible(), true);
  assert.equal(await ui("context-form").isVisible(), false);
  await page.emulateMedia({ media: "screen" });
  await page.evaluate(() => dispatchEvent(new Event("afterprint")));
  await ui("volume").fill("2000");
  await ui("context-form").locator('[type="submit"]').click();
  await waitText(ui("effect"), /1\s*040\s*000/);
  await page.reload();
  await waitText(ui("effect"), /1\s*040\s*000/);
  assert.equal(await ui("volume").inputValue(), "2000");

  await ui("reset").click();
  await waitText(ui("scenario-name"), "Рабочий сценарий");
  await page.reload();
  await waitText(ui("scenario-name"), "Рабочий сценарий");
  assert.equal(await ui("volume").inputValue(), "1000");
  const cycle = ui("variant-values").locator("tr").last();
  assert.deepEqual(await cycle.locator("td").allTextContents(), ["248", "313"]);
  await ui("process-file").setInputFiles(example("P002"));
  await waitText(ui("process-id"), "P002");
  await page.reload();
  await waitText(ui("process-id"), "P002");
  await tab("compare");
  assert.equal(await ui("reference").isVisible(), false);
  assert.equal(await ui("variant-result").getAttribute("hidden"), "");
  await ui("example").click();
  await waitText(ui("sample-menu"), "Уже оптимизированный внутренний запрос");
  assert.equal(await ui("sample-menu").locator('[aria-current="true"]').getAttribute("data-sample"), "P002");
  await page.keyboard.press("End");
  assert.equal(await page.locator(":focus").getAttribute("data-sample"), "P003");
  await page.keyboard.press("Escape");
  assert.equal(await ui("sample-menu").isVisible(), false);
  assert.equal(await page.locator(":focus").getAttribute("id"), "example");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
  await waitText(ui("process-id"), "P003");
  await tab("findings");
  assert.equal(await ui("apply-selected").isVisible(), false);
  await waitText(ui("analysis-summary"), "сохранить текущий процесс");
  const waiting = ui("screening-values").locator("tr").filter({hasText: "Ожидание"});
  await waitText(waiting, "3 мин");
  await waitText(waiting, "Ответственный контроль исключений");
  await waitText(waiting, "15 мин и 20%");

  await ui("process-file").setInputFiles(example("P001"));
  await waitText(ui("process-id"), "P001");
  await tab("compare");
  assert.equal(await ui("contributions").isVisible(), false);
  const offset = {scenario_id: "offset", process_id: "P001", name: "Перенос времени", step_overrides: [{
    step_id: "s1", technology: "none", rationale: "Проверка вклада при неизменном цикле.",
    processing_min: 6, waiting_min: 14, processing_assumption: "На ввод нужно две минуты меньше.",
    waiting_assumption: "Обработка начинается на две минуты позже."
  }]};
  await ui("scenario-file").setInputFiles({name: "offset.json", mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(offset))});
  await waitText(ui("scenario-name"), offset.name);
  await ui("contributions").locator("summary").click();
  assert.deepEqual(await ui("contribution-values").locator("td").allTextContents(), ["+2", "−2", "0"]);
  await ui("reset").click();
  await waitText(ui("scenario-name"), "Рабочий сценарий");
  assert.equal(await ui("contributions").isVisible(), false);
}

async function checkOptimization(page) {
  const ui = id => page.locator("#" + id);
  const tab = name => page.locator('[data-tab="' + name + '"]').click();
  const text = (id, value) => ui(id).filter({hasText: value}).waitFor();
  await ui("process-file").setInputFiles(example("P002"));
  await text("process-id", "P002");
  await tab("optimize");
  await text("pilot-gain", /^96$/);
  await text("pilot-stages", "Согласование руководителем");
  await ui("pilot-mode").selectOption("budget");
  await text("pilot-feedback", "Укажите оценку каждого этапа");
  await ui("pilot-value").fill("5");
  for (const [id, days] of Object.entries({s1:5, s2:3, s3:2, s4:10})) {
    await ui("pilot-efforts").locator('[data-step-id="' + id + '"]').fill(String(days));
  }
  await text("pilot-gain", "20,5");
  await text("pilot-explanation", "5 из 5");
  assert.equal(await ui("pilot-stages").locator("li").count(), 2);
  await ui("pilot-mode").selectOption("limit");
  await ui("pilot-objective").selectOption("work");
  await text("pilot-gain", /^18$/);
  await ui("pilot-mode").selectOption("target");
  await ui("pilot-value").fill("38.5");
  await text("pilot-gain", "38,5");
  assert.equal(await ui("pilot-stages").locator("li").count(), 3);
  await ui("pilot-choose").click();
  assert.equal(await ui("finding-list").locator('input:checked').count(), 3);
  await ui("apply-selected").click();
  await text("scenario-name", "Выбранные рекомендации");

  await tab("optimize");
  await ui("pilot-value").fill("1000");
  await text("pilot-explanation", "выше расчётного предела");
  await ui("checks-panel").locator("summary").click();
  await ui("checks-example").click();
  await text("checks-summary", "285");
  assert.equal(await ui("checks-sample").inputValue(), "holdout");
  await text("checks-effect", "177");
  await ui("checks-sample").selectOption("train");
  await text("checks-effect", "365");
  await ui("checks-file").setInputFiles({name: "invalid.json", mimeType: "application/json", buffer: Buffer.from("{}")});
  await text("checks-status", "от 1 до 12");
  assert.equal(await ui("checks-output").isVisible(), false);
  const profile = {checks: [{name:"A", duration_ms:0}], outcomes: {"0":2, "1":7}};
  await ui("checks-file").setInputFiles({name: "counts.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(profile))});
  await text("checks-source", "counts.json");
  assert.equal(await ui("checks-sample-label").isVisible(), false);
  await text("checks-effect", "без изменения");
  await ui("process-file").setInputFiles(example("P003"));
  await text("process-id", "P003");
  await tab("optimize");
  await text("pilot-gain", /^0$/);
  assert.equal(await ui("pilot-choose").isVisible(), false);
  assert.equal(await ui("checks-output").isVisible(), false);
}

(async () => {
  const browser = await firefox.launch();
  try {
    const page = await browser.newPage({ locale: "ru-RU" });
    page.setDefaultTimeout(7500);
    page.on("dialog", dialog => dialog.accept());
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await check(page);
    await checkOptimization(page);
    assert.deepEqual(errors, []);
    console.log("Browser checks passed");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
