import { useEffect, useId, useRef, useState } from "react";
import { strings, type Lang } from "../i18n/strings";
import { createSpeechAudio } from "../speechAudio";
import { SproutIcon } from "./Icons";
import { NewsPhoto } from "./NewsPhoto";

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
    listenEnglish: "Listen in English",
    listenKannada: "Listen in Kannada",
    listening: "Preparing audio…",
    stopEnglish: "Stop English audio",
    stopKannada: "Stop Kannada audio",
    audioConsent: "Making a new recording sends this public brief to Sarvam for audio.",
    audioOffline: "Only saved recordings can play offline.",
    audioSaved: "Both recordings are available to play.",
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
    issued: "Issued",
    validThrough: "Valid through",
    checked: "Last checked",
    englishPdf: "English PDF",
    kannadaPdf: "Kannada PDF",
    stale: "Older report",
    reference: "State bulletin",
    expired: "The farm advisory has expired.",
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
    listenEnglish: "ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಕೇಳಿ",
    listenKannada: "ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ",
    listening: "ಧ್ವನಿ ತಯಾರಾಗುತ್ತಿದೆ…",
    stopEnglish: "ಇಂಗ್ಲಿಷ್ ಧ್ವನಿ ನಿಲ್ಲಿಸಿ",
    stopKannada: "ಕನ್ನಡ ಧ್ವನಿ ನಿಲ್ಲಿಸಿ",
    audioConsent: "ಹೊಸ ಧ್ವನಿ ತಯಾರಿಸಲು ಈ ಸಾರ್ವಜನಿಕ ಸುದ್ದಿಯನ್ನು ಸರ್ವಂಗೆ ಕಳುಹಿಸಲಾಗುತ್ತದೆ.",
    audioOffline: "ಇಂಟರ್ನೆಟ್ ಇಲ್ಲದಾಗ ಉಳಿಸಿದ ಧ್ವನಿಯನ್ನು ಮಾತ್ರ ಕೇಳಬಹುದು.",
    audioSaved: "ಎರಡೂ ಭಾಷೆಯ ಧ್ವನಿ ಕೇಳಲು ಲಭ್ಯವಿದೆ.",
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
    issued: "ಬಿಡುಗಡೆ ದಿನಾಂಕ",
    validThrough: "ಮಾನ್ಯವಾಗಿರುವ ಕೊನೆಯ ದಿನ",
    checked: "ಕೊನೆಯ ಬಾರಿ ಪರಿಶೀಲಿಸಿದ ದಿನ",
    englishPdf: "ಇಂಗ್ಲಿಷ್ PDF",
    kannadaPdf: "ಕನ್ನಡ PDF",
    stale: "ಹಳೆಯ ವರದಿ",
    reference: "ರಾಜ್ಯ ಬುಲೆಟಿನ್",
    expired: "ಕೃಷಿ ಸಲಹೆಯ ಅವಧಿ ಮುಗಿದಿದೆ.",
  },
} satisfies Record<Lang, Record<string, string>>;

type Localized = Record<Lang, string>;
type Source = Localized & { id: string; url: string };
type BulletinDocument = { lang: Lang; url: string };
type Item = {
  kind: "price" | "weather" | "advisory";
  status: "current" | "stale" | "missing" | "unavailable" | "reference";
  title: Localized;
  summary: Localized;
  date: string | null;
  valid_until: string | null;
  bulletin: string | null;
  checked_on: string | null;
  sources: Source[];
  documents: BulletinDocument[];
};
type Brief = { as_of: string; districts: string[]; items: Item[] };
type Filters = { crop: string; cropKn?: string; district: string };
type Crop = { name: string; kn: string };
type CropList = { main: Crop[]; more: { crops: Crop[] }[] };
type SpeechAudio = ReturnType<typeof createSpeechAudio>;
type SavedAudio = { key: string; tracks: string[] };
type AudioCache = Partial<Record<Lang, SavedAudio>>;
type AudioState = { lang: Lang; phase: "loading" | "playing" | "ready" };
type AudioSession = { lang: Lang; index: number; tracks: string[] };

const selectionKey = "maaru.farmBrief.selection";
const defaultCrop = "Tomato";
const legacyBriefPrefix = "maaru.farmBrief.v2:";
const audioKey = "maaru.farmBrief.audio.v2";
const audioCacheLimit = 2_000_000;
const speechLimit = 500;
const controlClass = "min-h-11 rounded-xl px-3 py-2 text-sm font-semibold";
const calendarDate = /^\d{4}-\d{2}-\d{2}$/;
const bulletinPath = /^\/api\/farm-brief\/imd\/(en|kn)\/[0-9a-f]{64}$/;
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

function save(key: string, value: Brief | Filters | AudioCache) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Some browsers block storage or have reached their storage quota.
  }
}

function readAudioEntry(value: unknown): SavedAudio | undefined {
  const entry = value as Partial<SavedAudio> | null;
  if (typeof entry?.key !== "string" || !Array.isArray(entry.tracks) || !entry.tracks.length) return;
  if (!entry.tracks.every((track) => typeof track === "string" && track.startsWith("data:audio/wav;base64,"))) return;
  if (entry.tracks.reduce((size, track) => size + track.length, 0) > audioCacheLimit) return;
  return { key: entry.key, tracks: entry.tracks };
}

function readAudioCache(): AudioCache {
  const value = readSaved(audioKey);
  const single = readAudioEntry(value);
  if (single) {
    // Older versions saved only one language. Its key includes the language.
    const lang = single.key.startsWith(`${legacyBriefPrefix}kn:`) ? "kn" : "en";
    return { [lang]: single };
  }
  const entries = value as Record<Lang, unknown> | null;
  return { en: readAudioEntry(entries?.en), kn: readAudioEntry(entries?.kn) };
}

function readSavedBrief(key: string, query: string) {
  const saved = parseBrief(readSaved(key));
  if (saved) return saved;
  // The same API response used to be stored separately for each app language.
  const en = parseBrief(readSaved(`${legacyBriefPrefix}en:${query}`));
  const kn = parseBrief(readSaved(`${legacyBriefPrefix}kn:${query}`));
  if (!en || !kn) return en ?? kn;
  return kn.as_of > en.as_of ? kn : en;
}

function parseBulletinDocuments(value: unknown): BulletinDocument[] {
  if (!Array.isArray(value)) return [];
  const documents = new Map<Lang, BulletinDocument>();
  for (const entry of value) {
    const lang = entry?.lang;
    const url = entry?.url;
    if ((lang !== "en" && lang !== "kn") || typeof url !== "string") continue;
    const match = bulletinPath.exec(url);
    if (match?.[0] === url && match[1] === lang) documents.set(lang, { lang, url });
  }
  return [...documents.values()];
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
    items: items.map(({ kind, status, title, summary, date, valid_until, bulletin, checked_on, sources, documents }) => ({
      kind,
      status,
      title: { en: title.en, kn: title.kn },
      summary: { en: summary.en, kn: summary.kn },
      date: typeof date === "string" ? date : null,
      valid_until: typeof valid_until === "string" && calendarDate.test(valid_until) ? valid_until : null,
      bulletin: typeof bulletin === "string" ? bulletin : null,
      checked_on: typeof checked_on === "string" && calendarDate.test(checked_on) ? checked_on : null,
      sources: sources.filter((source) => source && localized(source) && typeof source.id === "string"
        && typeof source.url === "string" && source.url.startsWith("https://"))
        .map(({ en, kn, id, url }) => ({ en, kn, id, url })),
      documents: kind === "advisory" ? parseBulletinDocuments(documents) : [],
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

function isExpiredAdvisory(item: Item, today: string) {
  return item.kind === "advisory" && item.valid_until !== null && item.valid_until < today;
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

function BriefAudio({ scripts, identities, lang, online, speechAudio, checkValidity }: {
  scripts: Record<Lang, string[]>; identities: Record<Lang, string>; lang: Lang; online: boolean;
  speechAudio: SpeechAudio; checkValidity: () => boolean;
}) {
  const words = copy[lang];
  const descriptionId = useId();
  const audio = useRef<HTMLAudioElement>(null);
  const run = useRef(0);
  const session = useRef<AudioSession | null>(null);
  const [tracks, setTracks] = useState<Record<Lang, string[]>>(() => {
    const saved = readAudioCache();
    const files = (edition: Lang) => {
      const entry = saved[edition];
      return entry?.key === identities[edition] && entry.tracks.length === scripts[edition].length ? entry.tracks : [];
    };
    return { en: files("en"), kn: files("kn") };
  });
  const [state, setState] = useState<AudioState | null>(null);
  const [message, setMessage] = useState<"audioReady" | "audioFailed" | null>(null);

  useEffect(() => {
    const player = audio.current;
    return () => {
      run.current++;
      player?.pause();
    };
  }, []);

  const playTrack = async (next: AudioSession, operation: number) => {
    const player = audio.current;
    if (!player || operation !== run.current || !checkValidity()) return;
    session.current = next;
    player.src = next.tracks[next.index];
    await player.play();
    if (operation === run.current) setState({ lang: next.lang, phase: "playing" });
  };

  const showFailure = (error: unknown, operation: number, edition: Lang) => {
    if (operation !== run.current) return;
    const ready = error instanceof DOMException && error.name === "NotAllowedError";
    if (!ready) session.current = null;
    setState(ready ? { lang: edition, phase: "ready" } : null);
    setMessage(ready ? "audioReady" : "audioFailed");
  };

  const play = async (edition: Lang) => {
    const player = audio.current;
    if (!player || state?.phase === "loading") return;
    if (state?.phase === "playing" && state.lang === edition) {
      run.current++;
      player.pause();
      session.current = null;
      setState(null);
      return;
    }
    if (!checkValidity()) return;
    const index = state?.phase === "ready" && session.current?.lang === edition ? session.current.index : 0;
    const operation = ++run.current;
    player.pause();
    session.current = null;
    setMessage(null);
    setState({ lang: edition, phase: "loading" });
    try {
      let files = tracks[edition];
      if (!files.length) {
        files = await Promise.all(scripts[edition].map((script) => speechAudio(script, edition, true)));
        if (operation !== run.current || !checkValidity()) return;
        setTracks((previous) => ({ ...previous, [edition]: files }));
        if (files.reduce((size, source) => size + source.length, 0) <= audioCacheLimit) {
          save(audioKey, { ...readAudioCache(), [edition]: { key: identities[edition], tracks: files } });
        }
      }
      await playTrack({ lang: edition, index, tracks: files }, operation);
    } catch (error) {
      showFailure(error, operation, edition);
    }
  };

  const ended = () => {
    const current = session.current;
    if (!current || !audio.current?.ended) return;
    const index = current.index + 1;
    if (index < current.tracks.length && checkValidity()) {
      const operation = run.current;
      void playTrack({ ...current, index }, operation).catch((error) => showFailure(error, operation, current.lang));
      return;
    }
    session.current = null;
    setState(null);
  };

  const editions: Lang[] = lang === "kn" ? ["kn", "en"] : ["en", "kn"];
  const hasBoth = tracks.en.length > 0 && tracks.kn.length > 0;
  return (
    <div>
      <div className="flex flex-wrap gap-2">
        {editions.map((edition) => {
          const playing = state?.phase === "playing" && state.lang === edition;
          const label = playing
            ? (edition === "kn" ? words.stopKannada : words.stopEnglish)
            : (edition === "kn" ? words.listenKannada : words.listenEnglish);
          const tone = playing || edition === lang ? "bg-leaf-900 text-white" : "bg-leaf-100 text-leaf-900";
          return (
            <button key={edition} type="button" aria-describedby={descriptionId}
              disabled={state?.phase === "loading" || (!playing && !online && !tracks[edition].length)}
              className={`${controlClass} ${tone} inline-flex items-center gap-2 disabled:bg-stone-100 disabled:text-stone-600`}
              onClick={() => void play(edition)}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true" className="h-5 w-5 shrink-0">
                {playing ? <rect x="6" y="6" width="12" height="12" rx="2" />
                  : <path strokeLinecap="round" strokeLinejoin="round" d="M3 9h4l5-4v14l-5-4H3zM15 9a4 4 0 0 1 0 6m3-9a8 8 0 0 1 0 12" />}
              </svg>
              {label}
            </button>
          );
        })}
      </div>
      <p id={descriptionId} className="mt-1.5 text-xs text-stone-700">{hasBoth ? words.audioSaved : online ? words.audioConsent : words.audioOffline}</p>
      <p className="text-sm text-amber-900" role="status">{state?.phase === "loading" ? words.listening : message && words[message]}</p>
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

function BulletinLinks({ documents, lang }: { documents: BulletinDocument[]; lang: Lang }) {
  const words = copy[lang];
  const editions: Lang[] = lang === "kn" ? ["kn", "en"] : ["en", "kn"];
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {editions.map((edition) => {
        const document = documents.find((entry) => entry.lang === edition);
        return document && (
          <a key={edition} href={document.url} hrefLang={edition} target="_blank" rel="noopener noreferrer"
            className={`${controlClass} inline-flex items-center ${edition === lang ? "bg-leaf-900 text-white" : "bg-leaf-100 text-leaf-900"}`}>
            {edition === "kn" ? words.kannadaPdf : words.englishPdf}
          </a>
        );
      })}
    </div>
  );
}

function AdvisoryDates({ item, lang }: { item: Item; lang: Lang }) {
  const words = copy[lang];
  const dates = [
    [words.issued, item.date],
    [words.validThrough, item.valid_until],
    [words.checked, item.checked_on],
  ];
  if (!item.bulletin && !dates.some(([, value]) => value)) return null;
  return (
    <p className="my-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-stone-700">
      {item.bulletin && <span>{words.bulletin} {item.bulletin}</span>}
      {dates.map(([label, value]) => value && (
        <span key={label}>{label} <time dateTime={value}>{dateLabel(value, lang)}</time></span>
      ))}
    </p>
  );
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
  const cacheKey = `maaru.farmBrief.v3:${query}`;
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
    const backup = readSavedBrief(cacheKey, query);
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
  const activeItems = brief?.items.filter((item) => !isExpiredAdvisory(item, today)) ?? [];
  const items = brief?.items.filter((item) => !isExpiredAdvisory(item, today) || item.documents.length > 0) ?? [];
  const expired = brief && activeItems.length < brief.items.length;
  const activeBrief = brief && activeItems.length ? { ...brief, items: activeItems } : null;
  const scripts = activeBrief && { en: spokenBrief(activeBrief, "en"), kn: spokenBrief(activeBrief, "kn") };
  const identities = scripts && {
    en: `${legacyBriefPrefix}en:${query}:${JSON.stringify(scripts.en)}`,
    kn: `${legacyBriefPrefix}kn:${query}:${JSON.stringify(scripts.kn)}`,
  };
  const checkValidity = () => {
    const currentDay = indiaDate();
    if (currentDay !== today) setToday(currentDay);
    return !activeItems.some((item) => isExpiredAdvisory(item, currentDay));
  };

  return (
    <div className="space-y-3 px-4 pb-4 pt-1">
      <p className="break-words text-sm font-medium text-leaf-900">{cropLabel(filters, lang)} · {filters.district || words.allDistricts}</p>
      <div role="status" className="text-sm text-stone-700 empty:hidden">
        {loading && <p>{words.loading}</p>}
        {!online && <p className="font-medium text-amber-900">{words.offline}</p>}
        {failed && <p className="font-medium text-amber-900">{words.unavailable}</p>}
        {brief && <p className={saved ? "font-medium text-amber-900" : "text-xs"}>{saved ? words.saved : words.dated} · {date}</p>}
        {brief && !brief.items.length && <p>{words.empty}</p>}
        {expired && <p className="font-medium text-amber-900">{words.expired}</p>}
      </div>
      {scripts && identities && <BriefAudio key={JSON.stringify(identities)} scripts={scripts} identities={identities} lang={lang} online={online}
        speechAudio={speechAudio} checkValidity={checkValidity} />}
      {failed && <button type="button" className={`${controlClass} bg-leaf-100 text-leaf-900`} onClick={() => setRetry((n) => n + 1)}>{words.retry}</button>}
      <BriefFilters value={filters} districts={brief?.districts ?? []} lang={lang} online={online} onApply={onApply} />
      {items.length > 0 && (
        <>
          <ul className="space-y-3">
            {items.map((item) => {
              const itemExpired = isExpiredAdvisory(item, today);
              const advisory = item.kind === "advisory";
              const older = itemExpired || item.status === "stale";
              const showPhoto = !itemExpired && (item.status === "current" || item.status === "reference");
              return (
                <li className="overflow-hidden rounded-2xl border border-leaf-100" key={item.kind}>
                  {showPhoto && <NewsPhoto kind={item.kind} lang={lang} />}
                  <div className="space-y-1 px-3 py-3">
                    <h2 className="font-semibold text-leaf-900">{item.title[lang]}</h2>
                    {older && (
                      <p className="text-xs font-medium text-amber-900">
                        {words.stale}{!advisory && item.date && <> · <time dateTime={item.date}>{dateLabel(item.date, lang)}</time></>}
                      </p>
                    )}
                    {!older && item.status === "reference" && <p className="text-xs font-medium text-stone-700">{words.reference}</p>}
                    {advisory && <AdvisoryDates item={item} lang={lang} />}
                    {!itemExpired && <p className="break-words text-sm text-ink">{item.summary[lang]}</p>}
                    {item.documents.length > 0 && <BulletinLinks documents={item.documents} lang={lang} />}
                  </div>
                </li>
              );
            })}
          </ul>
          <BriefSources items={items} lang={lang} />
        </>
      )}
    </div>
  );
}

export function FarmBrief({ lang, villageId }: { lang: Lang; villageId?: string | null }) {
  const id = useId();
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
    <section aria-labelledby={id} className="rounded-3xl bg-white shadow-sm ring-1 ring-leaf-100">
      <div className="flex items-center gap-3 px-4 pb-2 pt-4 text-leaf-900">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-leaf-100 text-leaf-700">
          <SproutIcon className="h-6 w-6" />
        </span>
        <h1 id={id} className="text-2xl font-bold leading-tight">{copy[lang].title}</h1>
      </div>
      <BriefPanel lang={lang} villageId={villageId} filters={filters} speechAudio={speechAudio}
        onApply={(value) => { setFilters(value); save(selectionKey, value); }} />
    </section>
  );
}
