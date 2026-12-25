import type { Lang } from "./api";

export function Brand({ lang }: { lang: Lang }) {
  return (
    <span className="brandmark">
      <svg width="28" height="28" viewBox="0 0 36 36" aria-hidden="true">
        <path
          d="M2 9Q10 9 16 15L16 32Q10 26 2 26ZM34 9Q26 9 20 15V32Q26 26 34 26Z"
          fill="currentColor"
        />
        <path
          className="star"
          d="M18 0Q19 7 25 7Q19 8 18 14Q17 8 11 7Q17 7 18 0"
        />
      </svg>
      {lang === "hi" ? "स्वाध्याय" : "Swadhyay"}
    </span>
  );
}
