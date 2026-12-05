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
  await tab("compare");
  await ui("reference").click();
  await waitText(ui("effect"), /520\s*000/);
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
  await ui("process-file").setInputFiles(example("P002"));
  await waitText(ui("process-id"), "P002");
  await page.reload();
  await waitText(ui("process-id"), "P002");
  await tab("compare");
  assert.equal(await ui("reference").isVisible(), false);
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
    assert.deepEqual(errors, []);
    console.log("Browser checks passed");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
