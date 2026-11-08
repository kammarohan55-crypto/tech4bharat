import { describe, expect, it } from "vitest";
import { strings } from "./strings";

describe("strings", () => {
  it("has the same keys in Kannada and English", () => {
    expect(Object.keys(strings.kn).sort()).toEqual(Object.keys(strings.en).sort());
  });

  it("has no empty strings", () => {
    for (const lang of ["kn", "en"] as const) {
      for (const [key, value] of Object.entries(strings[lang])) {
        expect(value.trim(), `${lang}.${key}`).not.toBe("");
      }
    }
  });

  it("Kannada strings actually contain Kannada script", () => {
    expect(strings.kn.appName).toMatch(/[ಀ-೿]/);
    expect(strings.kn.tagline).toMatch(/[ಀ-೿]/);
  });

  it("states no numeric facts (numbers must come from the API)", () => {
    for (const lang of ["kn", "en"] as const) {
      for (const [key, value] of Object.entries(strings[lang])) {
        expect(/[\d೦-೯₹%]/.test(value) && !value.includes("python -m"), `${lang}.${key}: ${value}`).toBe(false);
      }
    }
  });
});
