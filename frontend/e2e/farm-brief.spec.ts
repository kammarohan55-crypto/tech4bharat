import { expect, test } from "@playwright/test";

// Test-only response based on the 1 December official Karnataka Agromet bulletin and the reviewed Tomato notice.
const english = "/api/farm-brief/imd/en/80303817067584e650155731f73ee62876be03b9c1c2dc9bdb1c0cc60f42d02a";
const kannada = "/api/farm-brief/imd/kn/9a7618d798f10bfb2748b5ba02dded137649b52c942b57ed4c7a2f07fc41c6db";
const summary = {
  en: "For tomatoes nearing harvest, IMD advises light, regular irrigation to keep soil moisture steady.",
  kn: "ಕಟಾವಿಗೆ ಹತ್ತಿರವಿರುವ ಟೊಮೆಟೊ ಬೆಳೆಗೆ ಮಣ್ಣಿನ ತೇವಾಂಶ ಸ್ಥಿರವಾಗಿರಲು ನಿಯಮಿತವಾಗಿ ಹಗುರ ನೀರಾವರಿ ನೀಡುವಂತೆ ಐಎಂಡಿ ಸಲಹೆ ನೀಡಿದೆ.",
};
const advisory = {
  kind: "advisory",
  status: "current",
  title: { en: "Official farm advisory", kn: "ಅಧಿಕೃತ ಕೃಷಿ ಸಲಹೆ" },
  summary,
  date: "2026-12-01",
  valid_until: "2026-12-07",
  checked_on: "2026-12-04",
  bulletin: "96/2026",
  sources: [],
  documents: [
    { lang: "en", url: english },
    { lang: "kn", url: kannada },
    { lang: "kn", url: english },
    { lang: "en", url: "https://mausam.imd.gov.in/bengaluru/mcdata/agromete.pdf" },
  ],
};

for (const lang of ["en", "kn"] as const) {
  test(`Farm Brief gives the app's language priority and keeps archived IMD links (${lang})`, async ({ page, context }) => {
    const words = lang === "kn"
      ? { brief: "ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿ", news: "ಸುದ್ದಿ", home: "ರೈತರು", first: "ಕನ್ನಡ PDF", second: "ಇಂಗ್ಲಿಷ್ PDF", saved: "ಉಳಿಸಿದ ಕೃಷಿ ಸುದ್ದಿ", older: "ಹಳೆಯ ವರದಿ", listen: ["ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ", "ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಕೇಳಿ"] }
      : { brief: "Today's Farm Brief", news: "News", home: "Farmer", first: "English PDF", second: "Kannada PDF", saved: "Saved brief", older: "Older report", listen: ["Listen in English", "Listen in Kannada"] };
    await page.clock.setFixedTime(new Date("2026-12-07T23:59:00+05:30"));
    await page.addInitScript((language) => localStorage.setItem("maaru.lang", language), lang);
    await page.route((url) => url.pathname === "/api/farm-brief", (route) => route.fulfill({
      json: { as_of: "2026-12-04", districts: ["Mysuru"], items: [advisory] },
    }));
    await page.goto("/news");
    await expect(page.getByRole("heading", { level: 1, name: words.brief })).toBeVisible();
    const nav = page.getByRole("navigation");
    await expect(nav.getByRole("button", { name: words.news, exact: true })).toHaveAttribute("aria-current", "page");
    const card = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: advisory.title[lang] }) });
    const links = card.locator('a[href^="/api/farm-brief/imd/"]');
    await expect(links).toHaveText([words.first, words.second]);
    await expect(links.nth(0)).toHaveAttribute("href", lang === "kn" ? kannada : english);
    await expect(links.nth(1)).toHaveAttribute("href", lang === "kn" ? english : kannada);
    for (const link of await links.all()) {
      await expect(link).toHaveAttribute("target", "_blank");
      await expect(link).toHaveAttribute("rel", /\bnoopener\b/);
      await expect.poll(async () => (await link.boundingBox())?.height).toBeGreaterThanOrEqual(44);
    }
    await expect(card.getByText(summary[lang], { exact: true })).toBeVisible();
    await expect(card.locator(`time[datetime="${advisory.date}"]`)).toBeVisible();
    await expect(card.locator(`time[datetime="${advisory.valid_until}"]`)).toBeVisible();
    await expect(card.locator(`time[datetime="${advisory.checked_on}"]`)).toBeVisible();
    expect(await card.evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual((await card.boundingBox())?.width ?? 0);

    await nav.getByRole("button", { name: words.home, exact: true }).click();
    await context.setOffline(true);
    await page.clock.setFixedTime(new Date("2026-12-08T00:00:00+05:30"));
    await nav.getByRole("button", { name: words.news, exact: true }).click();

    await expect(page.getByRole("status").filter({ hasText: words.saved }).locator('time[datetime="2026-12-04"]')).toBeVisible();
    await expect(card.getByText(words.older, { exact: true })).toBeVisible();
    await expect(card.getByText(summary[lang], { exact: true })).toHaveCount(0);
    for (const listen of words.listen) {
      await expect(page.getByRole("button", { name: listen, exact: true })).toHaveCount(0);
    }
    await expect(links).toHaveText([words.first, words.second]);
  });
}

test("News opens from the home shortcut and reads either language without changing the page language", async ({ page }) => {
  const spoken: { lang: string; text: string; consent: boolean }[] = [];
  await page.clock.setFixedTime(new Date("2026-12-04T12:00:00+05:30"));
  await page.addInitScript(() => {
    localStorage.setItem("maaru.lang", "en");
    // Exercise the controller without a live Sarvam call or platform audio output.
    HTMLMediaElement.prototype.play = function () {
      setTimeout(() => this.dispatchEvent(new Event("ended")), 60);
      return Promise.resolve();
    };
  });
  await page.route((url) => url.pathname === "/api/farm-brief", (route) => route.fulfill({
    json: { as_of: "2026-12-04", districts: ["Mysuru"], items: [advisory] },
  }));
  await page.route("**/api/speech/tts", (route) => {
    spoken.push(route.request().postDataJSON());
    return route.fulfill({ json: { audio_wav_b64: "UklGRg==" } });
  });
  await page.goto("/");
  await page.getByRole("link", { name: "Listen to today’s farm news" }).click();
  await expect(page).toHaveURL(/\/news$/);
  await expect(page.getByRole("heading", { level: 1, name: "Today's Farm Brief" })).toBeVisible();
  const photo = page.getByRole("img", { name: "A farmer harvesting paddy by hand in Raichur district" });
  await expect(photo).toBeVisible();
  await expect.poll(() => photo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Listen in Kannada", exact: true }).click();
  await expect.poll(() => spoken.filter((body) => body.lang === "kn").length).toBeGreaterThan(0);
  await page.getByRole("button", { name: "Listen in English", exact: true }).click();
  await expect.poll(() => spoken.filter((body) => body.lang === "en").length).toBeGreaterThan(0);
  expect(spoken.every((body) => body.consent)).toBe(true);
  expect(spoken.some((body) => body.lang === "kn" && body.text.includes(summary.kn))).toBe(true);
  expect(spoken.some((body) => body.lang === "en" && body.text.includes(summary.en))).toBe(true);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.goBack();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("heading", { name: "Where to sell today" })).toBeVisible();
});
