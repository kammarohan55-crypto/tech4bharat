import { expect, test, type Page } from "@playwright/test";

// Smoke tests for the farmer app on a 360 px phone, against the real production build and live data.
// They check what a farmer would see: every tab opens in Kannada and English without errors, nothing is wider
// than the screen, every control is at least 44 px tall, and the three main flows give an answer with its
// sources. Numbers themselves are checked by the backend tests; here we only check they are shown.

type Lang = "kn" | "en";
const TABS: Record<Lang, [string, string][]> = {
  kn: [["ರೈತರು", "ಇಂದು ಎಲ್ಲಿ ಮಾರಬೇಕು"], ["ಬೆಲೆಗಳು", "ಮಂಡಿ ಬೆಲೆಗಳು"], ["ಸಂಗ್ರಹ", "ಬೆಲೆ ಏರುತ್ತದೆಯೇ?"],
       ["ಯೋಜನೆಗಳು", "ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು"], ["ಪುರಾವೆ", "ಹಿಂದಿನ ದತ್ತಾಂಶದ ಮೇಲೆ ಪರೀಕ್ಷೆ (ಟೊಮೆಟೊ)"]],
  en: [["Farmer", "Where to sell today"], ["Prices", "Mandi prices"], ["Store", "Will the price go up?"],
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

// Wider than the screen, or a control a thumb cannot hit (golden rule: at least 44 px).
const layoutProblems = (page: Page) =>
  page.evaluate(() => {
    const out: string[] = [];
    if (document.documentElement.scrollWidth > window.innerWidth + 1) out.push(`page is ${document.documentElement.scrollWidth}px wide`);
    for (const el of document.querySelectorAll("button, select, summary, input:not([type=checkbox]):not([type=file])")) {
      const r = (el as HTMLElement).getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.height < 43.5) {
        out.push(`${el.tagName.toLowerCase()} "${(el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 40)}" is ${Math.round(r.height)} px`);
      }
    }
    return out;
  });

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
  expect(errors).toEqual([]);
});
