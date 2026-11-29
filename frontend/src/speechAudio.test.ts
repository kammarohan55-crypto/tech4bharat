import { afterEach, expect, it, vi } from "vitest";
import { createSpeechAudio } from "./speechAudio";

// Synthetic audio marker. No network or audio device is used.
const response = () => Response.json({ audio_wav_b64: "UklGRg==" });
afterEach(() => vi.unstubAllGlobals());

it("requires consent and reuses one synthesis for concurrent requests and replay", async () => {
  const fetch = vi.fn().mockImplementation(async () => response());
  vi.stubGlobal("fetch", fetch);
  const audio = createSpeechAudio();
  await expect(audio("test", "kn", false)).rejects.toThrow();
  expect(fetch).not.toHaveBeenCalled();
  const [first, second] = await Promise.all([audio("test", "kn", true), audio("test", "kn", true)]);
  expect(await audio("test", "kn", true)).toBe(second);
  expect(first).toBe(second);
  expect(fetch).toHaveBeenCalledTimes(1);
  await audio("test", "en", true);
  expect(fetch).toHaveBeenCalledTimes(2);
});

it("allows a fresh attempt after an outage", async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response(null, { status: 503 })).mockResolvedValueOnce(response());
  vi.stubGlobal("fetch", fetch);
  const audio = createSpeechAudio();
  await expect(audio("test", "kn", true)).rejects.toThrow();
  await expect(audio("test", "kn", true)).resolves.toMatch(/^data:audio\/wav/);
});
