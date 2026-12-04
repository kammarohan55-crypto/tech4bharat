import { useEffect, useId, useRef, useState } from "react";
import { strings, type Lang } from "../i18n/strings";
import { createSpeechAudio } from "../speechAudio";
import { SproutIcon } from "./Icons";

const copy = {
  en: {
    title: "Today's Farm Brief",
    loading: "Getting your update…",
    unavailable: "Could not get the farm brief.",
    offline: "You're offline.",
    empty: "No updates for this selection.",
    saved: "Saved brief",
    dated: "Brief dated",
    retry: "Try again",
    listen: "Listen",
    listening: "Preparing audio…",
    replay: "Play again",
    resume: "Continue",
    stop: "Stop",
    audioConsent: "Listen sends this public brief to Sarvam for audio.",
    audioOffline: "Connect to the internet for audio.",
    audioSaved: "Saved audio",
    audioFailed: "Audio is unavailable. You can read the brief below.",
    audioReady: "Tap again to hear the brief.",
    filters: "Choose crop and district",
    crop: "Crop",
    allCrops: "All crops",
    district: "District",
    allDistricts: "All districts",
    update: "Update brief",
    sources: "Sources and dates",
    bulletin: "Bulletin",
    stale: "Older report",
    reference: "State bulletin",
    expired: "The saved advisory has expired. Check the latest IMD bulletin.",
  },
  kn: {
    title: "ಇಂದಿನ ಕೃಷಿ ಸುದ್ದಿ",
    loading: "ಕೃಷಿ ಸುದ್ದಿ ಪಡೆಯಲಾಗುತ್ತಿದೆ…",
    unavailable: "ಕೃಷಿ ಸುದ್ದಿ ಸಿಗಲಿಲ್ಲ.",
    offline: "ಇಂಟರ್ನೆಟ್ ಸಂಪರ್ಕ ಇಲ್ಲ.",
    empty: "ಈ ಆಯ್ಕೆಗೆ ಹೊಸ ಮಾಹಿತಿ ಇಲ್ಲ.",
    saved: "ಉಳಿಸಿದ ಕೃಷಿ ಸುದ್ದಿ",
    dated: "ಸುದ್ದಿಯ ದಿನಾಂಕ",
    retry: "ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ",
    listen: "ಕೇಳಿ",
    listening: "ಧ್ವನಿ ತಯಾರಾಗುತ್ತಿದೆ…",
    replay: "ಮತ್ತೆ ಕೇಳಿ",
    resume: "ಮುಂದುವರಿಸಿ",
    stop: "ನಿಲ್ಲಿಸಿ",
    audioConsent: "ಕೇಳಿ ಒತ್ತಿದರೆ ಧ್ವನಿಗಾಗಿ ಈ ಸಾರ್ವಜನಿಕ ಸುದ್ದಿಯನ್ನು ಸರ್ವಂಗೆ ಕಳುಹಿಸಲಾಗುತ್ತದೆ.",
    audioOffline: "ಧ್ವನಿ ಕೇಳಲು ಇಂಟರ್ನೆಟ್ ಸಂಪರ್ಕ ಬೇಕು.",
    audioSaved: "ಉಳಿಸಿದ ಧ್ವನಿ",
    audioFailed: "ಧ್ವನಿ ಸಿಗಲಿಲ್ಲ. ಸುದ್ದಿಯನ್ನು ಕೆಳಗೆ ಓದಬಹುದು.",
    audioReady: "ಸುದ್ದಿ ಕೇಳಲು ಇನ್ನೊಮ್ಮೆ ಒತ್ತಿ.",
    filters: "ಬೆಳೆ ಮತ್ತು ಜಿಲ್ಲೆ ಆಯ್ಕೆ ಮಾಡಿ",
    crop: "ಬೆಳೆ",
    allCrops: "ಎಲ್ಲ ಬೆಳೆಗಳು",
    district: "ಜಿಲ್ಲೆ",
    allDistricts: "ಎಲ್ಲ ಜಿಲ್ಲೆಗಳು",
    update: "ಸುದ್ದಿ ಪಡೆಯಿರಿ",
    sources: "ಮೂಲಗಳು ಮತ್ತು ದಿನಾಂಕಗಳು",
    bulletin: "ಬುಲೆಟಿನ್",
    stale: "ಹಳೆಯ ವರದಿ",
    reference: "ರಾಜ್ಯ ಬುಲೆಟಿನ್",
    expired: "ಉಳಿಸಿದ ಸಲಹೆಯ ಅವಧಿ ಮುಗಿದಿದೆ. ಐಎಂಡಿಯ ಹೊಸ ಬುಲೆಟಿನ್ ನೋಡಿ.",
  },
} satisfies Record<Lang, Record<string, string>>;

type Localized = Record<Lang, string>;
type Source = Localized & { id: string; url: string };
type Item = {
  kind: "price" | "weather" | "advisory";
  status: "current" | "stale" | "missing" | "unavailable" | "reference";
  title: Localized;
  summary: Localized;
  date: string | null;
  valid_until: string | null;
  bulletin: string | null;
  sources: Source[];
};
type Brief = { as_of: string; districts: string[]; items: Item[] };
type Filters = { crop: string; cropKn?: string; district: string };
type Crop = { name: string; kn: string };
type CropList = { main: Crop[]; more: { crops: Crop[] }[] };
type SpeechAudio = ReturnType<typeof createSpeechAudio>;
type SavedAudio = { key: string; tracks: string[] };

const selectionKey = "maaru.farmBrief.selection";
const defaultCrop = "Tomato";
const audioKey = "maaru.farmBrief.audio.v2";
const audioCacheLimit = 2_000_000;
const speechLimit = 500;
const controlClass = "min-h-11 rounded-xl px-3 py-2 text-sm font-semibold";
const indiaCalendar = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata", calendar: "iso8601", numberingSystem: "latn", year: "numeric", month: "2-digit", day: "2-digit",
});

function readSaved(key: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function save(key: string, value: Brief | Filters | SavedAudio) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Some browsers block storage or have reached their storage quota.
  }
}

function parseBrief(value: unknown): Brief | null {
  const brief = value as Partial<Brief> | null;
  if (!brief || typeof brief.as_of !== "string" || !Array.isArray(brief.items)) return null;
  const localized = (text: Localized | undefined) => typeof text?.en === "string" && typeof text.kn === "string";
  const items = brief.items.slice(0, 3);
  if (!items.every((item) => item && ["price", "weather", "advisory"].includes(item.kind)
    && ["current", "stale", "missing", "unavailable", "reference"].includes(item.status)
    && localized(item.title) && localized(item.summary) && Array.isArray(item.sources))) return null;
  return {
    as_of: brief.as_of,
    districts: Array.isArray(brief.districts) ? brief.districts.filter((d) => typeof d === "string") : [],
    items: items.map(({ kind, status, title, summary, date, valid_until, bulletin, sources }) => ({
      kind,
      status,
      title: { en: title.en, kn: title.kn },
      summary: { en: summary.en, kn: summary.kn },
      date: typeof date === "string" ? date : null,
      valid_until: typeof valid_until === "string" && /^\d{4}-\d{2}-\d{2}$/.test(valid_until) ? valid_until : null,
      bulletin: typeof bulletin === "string" ? bulletin : null,
      sources: sources.filter((source) => source && localized(source) && typeof source.id === "string"
        && typeof source.url === "string" && source.url.startsWith("https://"))
        .map(({ en, kn, id, url }) => ({ en, kn, id, url })),
    })),
  };
}

function dateLabel(value: string, lang: Lang) {
  const day = new Date(value);
  return Number.isNaN(day.getTime()) ? value : new Intl.DateTimeFormat(`${lang}-IN`, {
    day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata",
  }).format(day);
}

function indiaDate() {
  const parts = indiaCalendar.formatToParts(new Date());
  return ["year", "month", "day"].map((field) => parts.find(({ type }) => type === field)?.value).join("-");
}

function spokenBrief(brief: Brief, lang: Lang): string[] {
  const words = copy[lang];
  const updates = brief.items.map(({ status, summary }) => status === "stale" ? `${words.stale}. ${summary[lang]}` : summary[lang]);
  // Speak the date in every recording so an offline replay still identifies the original brief.
  let track = `${words.dated} ${dateLabel(brief.as_of, lang)}.`;
  const tracks: string[] = [];
  // Keep updates intact when possible. The speech endpoint accepts 500 Unicode characters per track.
  for (const update of updates) {
    if (Array.from(`${track} ${update}`).length <= speechLimit) {
      track += ` ${update}`;
      continue;
    }
    tracks.push(track);
    const chars = Array.from(update);
    while (chars.length > speechLimit) {
      const window = chars.slice(0, speechLimit).join("");
      const boundary = window.lastIndexOf(" ");
      const length = boundary > 0 ? Array.from(window.slice(0, boundary)).length : speechLimit;
      tracks.push(chars.splice(0, length).join(""));
    }
    track = chars.join("").trim();
  }
  if (track) tracks.push(track);
  return tracks;
}

function BriefAudio({ scripts, identity, lang, online, speechAudio, checkValidity }: {
  scripts: string[]; identity: string; lang: Lang; online: boolean; speechAudio: SpeechAudio; checkValidity: () => boolean;
}) {
  const words = copy[lang];
  const descriptionId = useId();
  const audio = useRef<HTMLAudioElement>(null);
  const run = useRef(0);
  const nextTrack = useRef(0);
  const [tracks, setTracks] = useState<string[]>(() => {
    const saved = readSaved(audioKey) as Partial<SavedAudio> | null;
    if (saved?.key !== identity || !Array.isArray(saved.tracks) || saved.tracks.length !== scripts.length) return [];
    if (!saved.tracks.every((track) => typeof track === "string" && track.startsWith("data:audio/wav;base64,"))) return [];
    return saved.tracks.reduce((size, track) => size + track.length, 0) <= audioCacheLimit ? saved.tracks : [];
  });
  const [state, setState] = useState<"idle" | "loading" | "playing" | "ready">("idle");
  const [message, setMessage] = useState<"audioReady" | "audioFailed" | null>(null);

  useEffect(() => {
    const player = audio.current;
    return () => {
      run.current++;
      player?.pause();
    };
  }, []);

  const playTrack = async (files: string[], index: number, operation: number) => {
    const player = audio.current;
    if (!player || !checkValidity()) return;
    nextTrack.current = index;
    player.src = files[index];
    await player.play();
    if (operation === run.current) setState("playing");
  };

  const showFailure = (error: unknown, operation: number) => {
    if (operation !== run.current) return;
    const ready = error instanceof DOMException && error.name === "NotAllowedError";
    setState(ready ? "ready" : "idle");
    setMessage(ready ? "audioReady" : "audioFailed");
  };

  const play = async () => {
    const player = audio.current;
    if (!player) return;
    if (state === "playing") {
      player.pause();
      nextTrack.current = 0;
      setState("ready");
      return;
    }
    if (!checkValidity()) return;
    const operation = ++run.current;
    setMessage(null);
    try {
      let files = tracks;
      if (!files.length) {
        setState("loading");
        files = await Promise.all(scripts.map((script) => speechAudio(script, lang, true)));
        if (operation !== run.current) return;
        setTracks(files);
        if (files.reduce((size, source) => size + source.length, 0) <= audioCacheLimit) {
          save(audioKey, { key: identity, tracks: files });
        }
      }
      await playTrack(files, nextTrack.current, operation);
    } catch (error) {
      showFailure(error, operation);
    }
  };

  const ended = () => {
    const index = nextTrack.current + 1;
    if (index < tracks.length && checkValidity()) {
      const operation = run.current;
      void playTrack(tracks, index, operation).catch((error) => showFailure(error, operation));
      return;
    }
    nextTrack.current = 0;
    setState("ready");
  };

  const canPlay = tracks.length > 0;
  const label = { idle: words.listen, loading: words.listening, playing: words.stop, ready: nextTrack.current ? words.resume : words.replay }[state];
  return (
    <div>
      <button type="button" aria-describedby={descriptionId} disabled={state === "loading" || (!online && !canPlay)}
        className={`${controlClass} inline-flex items-center gap-2 bg-leaf-900 text-white disabled:bg-stone-600`}
        onClick={play}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" className="h-5 w-5">
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 9h4l5-4v14l-5-4H3zM15 9a4 4 0 0 1 0 6m3-9a8 8 0 0 1 0 12" />
        </svg>
        {label}
      </button>
      <p id={descriptionId} className="mt-1 text-xs text-stone-700">{canPlay ? words.audioSaved : online ? words.audioConsent : words.audioOffline}</p>
      <p className="text-sm text-amber-900" role="status">{message ? words[message] : null}</p>
      <audio ref={audio} preload="none" onEnded={ended} />
    </div>
  );
}

function BriefFilters({ value, districts, lang, online, onApply }: {
  value: Filters; districts: string[]; lang: Lang; online: boolean; onApply: (value: Filters) => void;
}) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<Crop[]>([]);
  const [draft, setDraft] = useState(value);
  const filterId = useId();
  const words = copy[lang];
  const fieldClass = "mt-1 block min-h-11 w-full rounded-xl border border-stone-300 bg-white px-2 text-base";

  useEffect(() => {
    if (!open || !online || list.length) return;
    const request = new AbortController();
    fetch("/api/sell/crops", { signal: request.signal }).then(async (response) => {
      if (!response.ok) return;
      const { main, more }: CropList = await response.json();
      if (!request.signal.aborted) setList([...main, ...more.flatMap((group) => group.crops)]);
    }).catch(() => undefined);
    return () => request.abort();
  }, [open, online, list.length]);

  return (
    <details className="border-t border-leaf-100" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="min-h-11 cursor-pointer py-2.5 text-sm font-medium text-leaf-900">{words.filters}</summary>
      <form className="space-y-2 pb-2" onSubmit={(event) => { event.preventDefault(); onApply(draft); }}>
        <div className="grid grid-cols-2 gap-2">
          <div className="min-w-0">
            <label htmlFor={`${filterId}-crop`} className="text-sm text-stone-700">{words.crop}</label>
            <select id={`${filterId}-crop`} className={fieldClass} value={draft.crop} onChange={(event) => {
              const crop = event.target.value;
              setDraft({ ...draft, crop, cropKn: list.find(({ name }) => name === crop)?.kn });
            }}>
              <option value="">{words.allCrops}</option>
              {draft.crop && !list.some(({ name }) => name === draft.crop) && <option value={draft.crop}>{cropLabel(draft, lang)}</option>}
              {list.map(({ name, kn }) => <option key={name} value={name}>{lang === "kn" ? kn : name}</option>)}
            </select>
          </div>
          <div className="min-w-0">
            <label htmlFor={`${filterId}-district`} className="text-sm text-stone-700">{words.district}</label>
            <select id={`${filterId}-district`} className={fieldClass} value={draft.district} onChange={(event) => setDraft({ ...draft, district: event.target.value })}>
              <option value="">{words.allDistricts}</option>
              {draft.district && !districts.includes(draft.district) && <option value={draft.district}>{draft.district}</option>}
              {districts.map((district) => <option key={district} value={district}>{district}</option>)}
            </select>
          </div>
        </div>
        <button type="submit" disabled={draft.crop === value.crop && draft.district === value.district}
          className={`${controlClass} bg-leaf-100 text-leaf-900 disabled:bg-stone-100 disabled:text-stone-600`}>{words.update}</button>
      </form>
    </details>
  );
}

function cropLabel(filters: Filters, lang: Lang) {
  if (!filters.crop) return copy[lang].allCrops;
  if (lang === "en") return filters.crop;
  return filters.cropKn ?? (filters.crop === defaultCrop ? strings.kn.cropTomato : filters.crop);
}

function BriefSources({ items, lang }: { items: Item[]; lang: Lang }) {
  const cited = items.filter(({ date, sources }) => date || sources.length);
  if (!cited.length) return null;
  return (
    <details className="border-t border-leaf-100">
      <summary className="min-h-11 cursor-pointer py-2.5 text-sm font-medium text-leaf-900">{copy[lang].sources}</summary>
      <ul className="space-y-2">
        {cited.map((item) => (
          <li key={item.kind}>
            <p className="text-sm font-medium text-stone-700">
              {item.title[lang]}{item.date && <> · <time dateTime={item.date}>{dateLabel(item.date, lang)}</time></>}
              {item.bulletin && <> · {copy[lang].bulletin} {item.bulletin}</>}
            </p>
            {item.sources.map((source) => (
              <a key={source.id} href={source.url} target="_blank" rel="noreferrer"
                className="flex min-h-11 items-center break-words text-sm text-leaf-800 underline">
                {source[lang]}
              </a>
            ))}
          </li>
        ))}
      </ul>
    </details>
  );
}

function BriefPanel({ lang, villageId, filters, speechAudio, onApply }: {
  lang: Lang; villageId?: string | null; filters: Filters; speechAudio: SpeechAudio; onApply: (value: Filters) => void;
}) {
  const words = copy[lang];
  const params = new URLSearchParams();
  if (filters.crop) params.set("crop", filters.crop);
  if (filters.district) params.set("district", filters.district);
  if (villageId) params.set("village_id", villageId);
  const query = params.toString();
  const cacheKey = `maaru.farmBrief.v2:${lang}:${query}`;
  const [online, setOnline] = useState(() => navigator.onLine);
  const [today, setToday] = useState(indiaDate);
  const [retry, setRetry] = useState(0);
  const [result, setResult] = useState<{ key: string; brief: Brief | null; status: "loading" | "ready" | "error" } | null>(null);

  useEffect(() => {
    const check = () => setOnline(navigator.onLine);
    const updateDay = () => setToday(indiaDate());
    const clock = window.setInterval(updateDay, 60_000);
    window.addEventListener("focus", updateDay);
    window.addEventListener("online", check);
    window.addEventListener("offline", check);
    return () => {
      window.clearInterval(clock);
      window.removeEventListener("focus", updateDay);
      window.removeEventListener("online", check);
      window.removeEventListener("offline", check);
    };
  }, []);

  useEffect(() => {
    const backup = parseBrief(readSaved(cacheKey));
    if (!online) {
      setResult((previous) => ({ key: cacheKey, status: "error", brief: previous?.key === cacheKey ? previous.brief : backup }));
      return;
    }
    const request = new AbortController();
    setResult({ key: cacheKey, status: "loading", brief: backup });
    fetch(`/api/farm-brief${query ? `?${query}` : ""}`, { signal: request.signal, cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("Brief unavailable");
        const brief = parseBrief(await response.json());
        if (!brief) throw new Error("Invalid brief");
        if (request.signal.aborted) return;
        save(cacheKey, brief);
        setResult({ key: cacheKey, status: "ready", brief });
      }).catch(() => {
        if (!request.signal.aborted) setResult({ key: cacheKey, status: "error", brief: backup });
      });
    return () => request.abort();
  }, [cacheKey, online, query, retry, today]);

  const active = result?.key === cacheKey ? result : null;
  const brief = active?.brief;
  const saved = Boolean(brief && (!online || active?.status !== "ready"));
  const loading = online && (!active || active.status === "loading");
  const failed = online && active?.status === "error";
  const date = brief && <time dateTime={brief.as_of}>{dateLabel(brief.as_of, lang)}</time>;
  const items = brief?.items.filter((item) => !(item.kind === "advisory" && item.valid_until && item.valid_until < today)) ?? [];
  const expired = brief && items.length < brief.items.length;
  const scripts = brief && items.length ? spokenBrief({ ...brief, items }, lang) : null;
  const audioIdentity = `${cacheKey}:${JSON.stringify(scripts)}`;
  const checkValidity = () => {
    const currentDay = indiaDate();
    if (currentDay !== today) setToday(currentDay);
    return !items.some((item) => item.kind === "advisory" && item.valid_until && item.valid_until < currentDay);
  };

  return (
    <div className="space-y-3 px-4 pb-3 pt-1">
      <p className="break-words text-sm font-medium text-leaf-900">{cropLabel(filters, lang)} · {filters.district || words.allDistricts}</p>
      <div role="status" className="text-sm text-stone-700 empty:hidden">
        {loading && <p>{words.loading}</p>}
        {!online && <p className="font-medium text-amber-900">{words.offline}</p>}
        {failed && <p className="font-medium text-amber-900">{words.unavailable}</p>}
        {brief && <p className={saved ? "font-medium text-amber-900" : "text-xs"}>{saved ? words.saved : words.dated} · {date}</p>}
        {brief && !brief.items.length && <p>{words.empty}</p>}
        {expired && <p className="font-medium text-amber-900">{words.expired}</p>}
      </div>
      {scripts && <BriefAudio key={audioIdentity} scripts={scripts} identity={audioIdentity} lang={lang} online={online} speechAudio={speechAudio}
        checkValidity={checkValidity} />}
      {failed && <button type="button" className={`${controlClass} bg-leaf-100 text-leaf-900`} onClick={() => setRetry((n) => n + 1)}>{words.retry}</button>}
      {items.length > 0 && (
        <>
          <ul className="divide-y divide-leaf-100">
            {items.map((item) => (
              <li className="py-2" key={item.kind}>
                <h3 className="font-semibold text-leaf-900">{item.title[lang]}</h3>
                {item.status === "stale" && (
                  <p className="text-xs font-medium text-amber-900">
                    {words.stale}{item.date && <> · <time dateTime={item.date}>{dateLabel(item.date, lang)}</time></>}
                  </p>
                )}
                {item.status === "reference" && <p className="text-xs font-medium text-stone-700">{words.reference}</p>}
                <p className="break-words text-sm text-ink">{item.summary[lang]}</p>
              </li>
            ))}
          </ul>
          <BriefSources items={items} lang={lang} />
        </>
      )}
      <BriefFilters value={filters} districts={brief?.districts ?? []} lang={lang} online={online} onApply={onApply} />
    </div>
  );
}

export function FarmBrief({ lang, villageId }: { lang: Lang; villageId?: string | null }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [speechAudio] = useState(createSpeechAudio);
  const [filters, setFilters] = useState<Filters>(() => {
    const stored = readSaved(selectionKey) as Partial<Filters> | null;
    return {
      crop: typeof stored?.crop === "string" ? stored.crop : defaultCrop,
      cropKn: typeof stored?.cropKn === "string" ? stored.cropKn : undefined,
      district: typeof stored?.district === "string" ? stored.district : "",
    };
  });

  return (
    <section className="rounded-3xl bg-white shadow-sm ring-1 ring-leaf-100">
      <h2>
        <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen((value) => !value)}
          className="flex min-h-14 w-full items-center gap-3 rounded-3xl px-4 py-3 text-left font-semibold text-leaf-900">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-leaf-100 text-leaf-700">
            <SproutIcon className="h-5 w-5" />
          </span>
          <span className="min-w-0 flex-1">{copy[lang].title}</span>
          <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"
            className={`h-5 w-5 shrink-0 ${open ? "rotate-180" : ""}`}>
            <path strokeLinecap="round" strokeLinejoin="round" d="m5 8 5 5 5-5" />
          </svg>
        </button>
      </h2>
      <div id={id} hidden={!open}>
        {open && <BriefPanel lang={lang} villageId={villageId} filters={filters} speechAudio={speechAudio}
          onApply={(value) => { setFilters(value); save(selectionKey, value); }} />}
      </div>
    </section>
  );
}
