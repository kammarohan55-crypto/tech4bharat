import type { Lang } from "../i18n/strings";

const photos = {
  price: {
    author: "S N Barid",
    source: "https://commons.wikimedia.org/wiki/File:Vegetable_stall.JPG",
    alt: {
      en: "Baskets of vegetables at Bengaluru's Jayanagar market",
      kn: "ಬೆಂಗಳೂರಿನ ಜಯನಗರ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಬುಟ್ಟಿಗಳಲ್ಲಿ ಇಟ್ಟ ತರಕಾರಿಗಳು",
    },
  },
  weather: {
    author: "Vraj Acharya, WELL Labs",
    source: "https://commons.wikimedia.org/wiki/File:Flooded_paddy_field_Raichur_Karnataka_India_monsoon_irrigation_July_2025.jpg",
    alt: {
      en: "Clouds over a flooded paddy field in Raichur district",
      kn: "ರಾಯಚೂರು ಜಿಲ್ಲೆಯ ನೀರು ತುಂಬಿದ ಭತ್ತದ ಗದ್ದೆಯ ಮೇಲೆ ಮೋಡಗಳು",
    },
  },
  advisory: {
    author: "Nanditha Gogate, WELL Labs",
    source: "https://commons.wikimedia.org/wiki/File:Farmer_manually_harvesting_rice_in_Raichur,_Karnataka.jpg",
    alt: {
      en: "A farmer harvesting paddy by hand in Raichur district",
      kn: "ರಾಯಚೂರು ಜಿಲ್ಲೆಯಲ್ಲಿ ಕೈಯಿಂದ ಭತ್ತ ಕೊಯ್ಯುತ್ತಿರುವ ರೈತ ಮಹಿಳೆ",
    },
  },
};

const caption = {
  en: { illustrative: "Illustrative photo", edited: "Cropped and resized" },
  kn: { illustrative: "ಸಾಂದರ್ಭಿಕ ಚಿತ್ರ", edited: "ಚಿತ್ರವನ್ನು ಕತ್ತರಿಸಿ ಗಾತ್ರ ಬದಲಿಸಲಾಗಿದೆ" },
};

const licenseUrl = "https://creativecommons.org/licenses/by-sa/4.0/";
const linkClass = "inline-flex min-h-11 items-center py-1 font-medium underline underline-offset-2";

export function NewsPhoto({ kind, lang }: { kind: keyof typeof photos; lang: Lang }) {
  const photo = photos[kind];
  return (
    <figure className="relative m-0 min-w-0">
      <img
        src={`${import.meta.env.BASE_URL}news/${kind}.webp`}
        alt={photo.alt[lang]}
        width={896}
        height={392}
        loading="lazy"
        decoding="async"
        className="block aspect-[16/7] h-auto max-h-56 w-full rounded-xl bg-leaf-50 object-cover"
      />
      <figcaption className="flex flex-wrap items-center gap-x-3 px-2 text-xs text-leaf-800">
        <span className="absolute top-2 left-2 rounded-md bg-leaf-950/90 px-2 py-1 font-medium text-white">
          {caption[lang].illustrative}
        </span>
        <a className={linkClass} href={photo.source} target="_blank" rel="noopener noreferrer" lang="en">
          {photo.author}
        </a>
        <a className={linkClass} href={licenseUrl} target="_blank" rel="noopener noreferrer" lang="en">
          CC BY-SA 4.0
        </a>
        <span className="sr-only">{caption[lang].edited}</span>
      </figcaption>
    </figure>
  );
}
