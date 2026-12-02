import { expect, test } from "@playwright/test";

// Live check (uses the real AI once): a "More crops" crop and a spoken bag weight reach the comparison.
test.skip(!process.env.MAARU_E2E_LIVE, "calls the real AI: set MAARU_E2E_LIVE=1 to run");
test("typed request with a More-crops crop and bag weight fills the form and compares (en)", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("maaru.lang", "en"));
  await page.goto("/");
  await page.getByRole("checkbox").first().check();
  await page.getByPlaceholder("Or type here").fill("I have 10 bags of brinjal, 50 kg each, I am in Kolar");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Brinjal, 10 bags \(50 kg each\)/)).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Yes, compare" }).click();
  await expect(page.getByText(/What you get for your 10 bags|No fresh price/)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByLabel(/kg/i).first()).toHaveValue("50");
});
