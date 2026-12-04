import { expect, test } from "@playwright/test";
import { layoutIssues } from "./layout";

test.use({ isMobile: true });

test("Kannada Farmer buttons leave room for wrapped labels on a 320 px phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.addInitScript(() => localStorage.setItem("maaru.lang", "kn"));
  await page.goto("/");
  await expect(page.getByRole("button", { name: "ಸಂಗ್ರಹಿಸಲೇ, ಈಗ ಮಾರಲೇ? ಇಲ್ಲಿ ನೋಡಿ" })).toBeVisible();
  await expect(page.getByRole("button", { name: "ಫೋಟೋ ತೆಗೆಯಿರಿ ಅಥವಾ ಆರಿಸಿ" })).toBeVisible();
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  expect(await page.evaluate(layoutIssues)).toEqual([]);
});

test("photo results leave room for the English audio and share buttons on a 360 px phone", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("maaru.lang", "en"));
  await page.route("**/api/quality/check", (route) => route.fulfill({
    json: {
      consent: true,
      produce: "tomato",
      tomato: { stage: "turning", say: { en: "The tomato is turning.", kn: "ಟೊಮೆಟೊ ಬಣ್ಣ ಬದಲಾಗುತ್ತಿದೆ." } },
    },
  }));
  await page.goto("/");
  const photo = page.locator("section").filter({ has: page.getByRole("heading", { name: "Check your crop from a photo" }) });
  const upload = photo.getByRole("button", { name: "Take or choose a photo" });
  await expect(upload).toBeDisabled();
  await photo.getByRole("checkbox").check();
  const fileChooser = page.waitForEvent("filechooser");
  await upload.click();
  await (await fileChooser).setFiles({
    name: "test.png",
    mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAACklEQVR42mNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==", "base64"),
  });
  await expect(photo.getByRole("button", { name: "Send result to Sarvam and listen" })).toBeVisible();
  await expect(photo.getByRole("button", { name: "Share", exact: true })).toBeVisible();
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  expect(await page.evaluate(layoutIssues)).toEqual([]);
});
