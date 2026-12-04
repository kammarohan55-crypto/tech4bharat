import { expect, test, type Page } from "@playwright/test";
import { layoutIssues } from "./layout";

// Smoke tests for the farmer app on a 360 px phone, against the real production build and live data.
// They check what a farmer would see: every tab opens in Kannada and English without errors, nothing is wider
// than the screen, every control is at least 44 px tall, and the three main flows give an answer with its
// sources. Numbers themselves are checked by the backend tests; here we only check they are shown.

type Lang = "kn" | "en";
const TABS: Record<Lang, [string, string][]> = {
  kn: [["ರೈತರು", "ಇಂದು ಎಲ್ಲಿ ಮಾರಬೇಕು"], ["ಬೆಲೆಗಳು", "ಮಂಡಿ ಬೆಲೆಗಳು"], ["ಸಂಗ್ರಹ", "ಬೆಲೆ ಏರುತ್ತದೆಯೇ?"],
       ["ಸುದ್ದಿ", "ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿ"],
       ["ಯೋಜನೆಗಳು", "ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು"], ["ಪುರಾವೆ", "ಹಿಂದಿನ ದತ್ತಾಂಶದ ಮೇಲೆ ಪರೀಕ್ಷೆ (ಟೊಮೆಟೊ)"]],
  en: [["Farmer", "Where to sell today"], ["Prices", "Mandi prices"], ["Store", "Will the price go up?"],
       ["News", "Today's Farm Brief"],
       ["Schemes", "Government schemes"], ["Evidence", "Tested on past data (tomato)"]],
};

async function open(page: Page, lang: Lang): Promise<string[]> {
  const errors: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript((l) => localStorage.setItem("maaru.lang", l), lang);
  await page.goto("/");
  return errors;
}

const tab = (page: Page, name: string) => page.getByRole("navigation").getByRole("button", { name, exact: true }).click();

// Every layout problem the farmer would see (e2e/layout.ts), with all "Details" panels opened.
const layoutProblems = async (page: Page) => {
  await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => ((d as HTMLDetailsElement).open = true)));
  await page.waitForTimeout(1500);
  return page.evaluate(layoutIssues);
};

for (const lang of ["kn", "en"] as const) {
  test(`every tab opens without errors at 360 px (${lang})`, async ({ page }) => {
    const errors = await open(page, lang);
    for (const [name, heading] of TABS[lang]) {
      await tab(page, name);
      await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
      await page.waitForLoadState("networkidle");
      expect(await layoutProblems(page), `${name} tab`).toEqual([]);
    }
    expect(errors).toEqual([]);
  });
}

test("where to sell: tomato from Srinivaspur gives mandis, totals and sources (en)", async ({ page }) => {
  const errors = await open(page, "en");
  await page.getByLabel("How much", { exact: true }).fill("50");
  await page.getByPlaceholder("Search your village").fill("Srinivaspur");
  await page.getByRole("button", { name: /^Srinivaspur/ }).first().click();
  await page.getByRole("button", { name: "Compare mandis" }).click();
  const result = page.getByText(/What you get for your 50 crates|No fresh price/);
  await expect(result).toBeVisible({ timeout: 60_000 });
  if (await page.getByText("What you get for your 50 crates").isVisible()) {
    await expect(page.getByText("best today")).toBeVisible();
    await expect(page.getByText(/Same price in both sources|Price from /).first()).toBeVisible();
  }
  expect(await layoutProblems(page)).toEqual([]);
  expect(errors).toEqual([]);
});

for (const lang of ["kn", "en"] as const) {
  test(`store: paddy price outlook and a plan with an answer (${lang})`, async ({ page }) => {
    const L = lang === "kn"
      ? { tab: "ಸಂಗ್ರಹ", paddy: "ಭತ್ತ", qty: "ಎಷ್ಟು ಬೆಳೆ ಇದೆ?", home: /ಮನೆ ಅಥವಾ ಹೊಲದಲ್ಲಿ/, own: /ನನ್ನದೇ ಹಣ/, wait: /ಕಾಯಬಲ್ಲೆ/, ask: "ಲೆಕ್ಕ ಹಾಕಿ", sell: "ಈಗ ಮಾರಿದರೆ", store: /ವರೆಗೆ ಸಂಗ್ರಹಿಸಿದರೆ/ }
      : { tab: "Store", paddy: "Paddy", qty: "How much do you have?", home: /At home or on the farm/, own: /My own money/, wait: /I can wait up to/, ask: "Work it out", sell: "Sell now", store: /^Store until/ };
    const errors = await open(page, lang);
    await tab(page, L.tab);
    await page.getByRole("button", { name: L.paddy, exact: true }).click();
    await expect(page.getByText(/₹[\d,]+/).first()).toBeVisible();
    await page.getByRole("textbox", { name: L.qty }).fill("10");
    await page.getByRole("button", { name: L.home }).click();
    await page.getByRole("button", { name: L.own }).click();
    await page.getByRole("button", { name: L.wait }).click();
    await page.getByRole("button", { name: L.ask }).click();
    await expect(page.getByText(L.sell, { exact: true })).toBeVisible();
    await expect(page.getByText(L.store).first()).toBeVisible();
    expect(await layoutProblems(page)).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("prices: tomato shows both official sources, cited (en)", async ({ page }) => {
  const errors = await open(page, "en");
  await tab(page, "Prices");
  await expect(page.getByRole("link", { name: /data\.gov\.in/ })).toBeVisible();
  await expect(page.getByRole("link", { name: "Krishi Marata Vahini (Karnataka State Agricultural Marketing Board)" })).toBeVisible();
  await expect(page.getByText(/Same price in both sources|not reported this week|Krishi Marata Vahini could not be reached/).first()).toBeVisible();
  expect(await layoutProblems(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("the layout check itself catches overlap, cut-off text and cramped buttons", async ({ page }) => {
  await page.setContent(`<main style="width:300px;font:16px sans-serif">
    <p style="position:absolute;top:10px;left:10px;margin:0">ಬೆಂಬಲ ಬೆಲೆ</p><p style="position:absolute;top:14px;left:20px;margin:0">₹2,441</p>
    <p style="position:absolute;top:60px;width:80px;overflow:hidden;white-space:nowrap;margin:0">Binny Mill (F&amp;V), Bangalore</p>
    <button style="position:absolute;top:100px;height:44px;width:90px;padding:0;border:1px solid #333;line-height:22px">ಬೆಂಗಳೂರು (ಯಶವಂತಪುರ) ₹27.04</button>
  </main>`);
  const issues = await page.evaluate(layoutIssues);
  expect(issues.some((i) => i.startsWith("text on text"))).toBe(true);
  expect(issues.some((i) => i.startsWith("cut off"))).toBe(true);
  expect(issues.some((i) => i.startsWith("text touches the edge"))).toBe(true);
});

test("server down mid-use: every tab says so, nothing crashes (en)", async ({ page }) => {
  const errors = await open(page, "en");
  await expect(page.getByRole("heading", { name: "Where to sell today" })).toBeVisible();
  await page.route("**/api/**", (route) => route.fulfill({ status: 503, contentType: "application/json", body: '{"detail":"down"}' }));
  for (const [name] of TABS.en) {
    await tab(page, name);
    await page.waitForTimeout(800);
    await expect(page.getByRole("navigation")).toBeVisible();
  }
  for (const name of ["Prices", "Schemes", "Evidence"]) {
    await tab(page, name);
    await expect(page.getByText("Could not load this. Check your internet and try again in a little while.").first()).toBeVisible();
  }
  await tab(page, "News");
  await expect(page.getByText("Could not get the farm brief.")).toBeVisible();
  await expect(page.getByText(/python|maaru\.cli/)).toHaveCount(0); // never a developer message on a farmer's screen
  await tab(page, "Store");
  await expect(page.getByText("Could not get the outlook. Check your internet and try again.")).toBeVisible();
  expect(errors.filter((e) => !e.includes("503") && !e.includes("Failed to load resource"))).toEqual([]);
});

test("AI busy: typing a request shows a clear message (en)", async ({ page }) => {
  const errors = await open(page, "en");
  await page.route("**/api/intake/text", (route) => route.fulfill({ status: 503, contentType: "application/json", body: '{"detail":"gemini temporarily unavailable"}' }));
  await page.getByRole("checkbox").first().check();
  await page.getByPlaceholder("Or type here").fill("I have 20 crates of tomato in Kolar");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/temporarily unavailable/)).toBeVisible();
  expect(errors.filter((e) => !e.includes("503") && !e.includes("Failed to load resource"))).toEqual([]);
});

test("a broken saved plan on the phone does not break the Store tab (en)", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("maaru.storePlan", '{"crop":"paddy","saved_at":"2026-12-01"}');
  });
  const errors = await open(page, "en");
  await tab(page, "Store");
  await expect(page.getByRole("heading", { name: "Will the price go up?" })).toBeVisible();
  await expect(page.getByText(/NaN|undefined/)).toHaveCount(0);
  expect(errors).toEqual([]);
});

for (const lang of ["kn", "en"] as const) {
  test(`accessibility: no serious or critical axe issues on any tab (${lang})`, async ({ page }) => {
    const { default: AxeBuilder } = await import("@axe-core/playwright");
    await open(page, lang);
    const found: string[] = [];
    for (const [name] of TABS[lang]) {
      await tab(page, name);
      await page.waitForLoadState("networkidle");
      await page.evaluate(() => document.querySelectorAll("main details").forEach((d) => ((d as HTMLDetailsElement).open = true)));
      const r = await new AxeBuilder({ page }).exclude(".leaflet-container").analyze();
      for (const v of r.violations.filter((v) => v.impact === "serious" || v.impact === "critical")) {
        found.push(`${name}: ${v.id} (${v.impact}) ×${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")}`);
      }
    }
    expect(found).toEqual([]);
  });
}

for (const width of [768, 1440]) {
  test(`every tab lays out cleanly at ${width} px (en)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors = await open(page, "en");
    for (const [name] of TABS.en) {
      await tab(page, name);
      await page.waitForLoadState("networkidle");
      expect(await layoutProblems(page), `${name} at ${width}`).toEqual([]);
    }
    expect(errors).toEqual([]);
  });
}

test("prices: route from a village to a mandi shows distance and travel options (en)", async ({ page }) => {
  const errors = await open(page, "en");
  await tab(page, "Prices");
  const search = page.getByPlaceholder("Search your village").last();
  await search.fill("Srinivaspur");
  await page.getByRole("button", { name: /^Srinivaspur/ }).first().click();
  await expect(page.getByText(/km/).first()).toBeVisible({ timeout: 60_000 });
  expect(await layoutProblems(page)).toEqual([]);
  expect(errors).toEqual([]);
});
