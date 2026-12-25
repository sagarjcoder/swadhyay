export function Brand() {
  return (
    <span className="brand">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden>
        <path
          d="M2 9Q10 9 16 15L16 32Q10 26 2 26ZM34 9Q26 9 20 15V32Q26 26 34 26Z"
          fill="currentColor"
        />
        <path
          d="M18 0Q19 7 25 7Q19 8 18 14Q17 8 11 7Q17 7 18 0"
          fill="#df682d"
        />
      </svg>
      Swadhyay
    </span>
  );
}
export function StudyArt() {
  return (
    <svg className="study-art" viewBox="0 0 520 400" aria-hidden="true">
      <defs>
        <pattern
          id="hatch"
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(34)"
        >
          <path d="M0 0V6" stroke="#173e35" strokeWidth="2" />
        </pattern>
        <pattern id="ruled" width="6" height="5" patternUnits="userSpaceOnUse">
          <path d="M0 0H6" stroke="#968775" strokeWidth=".8" />
        </pattern>
      </defs>
      <g
        fill="none"
        stroke="#20483e"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <circle cx="265" cy="190" r="158" fill="#f5d691" stroke="none" />
        <circle
          cx="265"
          cy="190"
          r="173"
          strokeDasharray="2 9"
          strokeWidth="1.4"
        />
        <ellipse
          cx="252"
          cy="360"
          rx="205"
          ry="14"
          fill="#143e34"
          opacity=".13"
          stroke="none"
        />
        <g transform="rotate(-25 257 155)">
          <ellipse
            cx="260"
            cy="167"
            rx="244"
            ry="64"
            strokeDasharray="6 7"
            strokeWidth="1.6"
          />
          <circle cx="430" cy="121" r="9" fill="#da6332" />
          <path d="M98 125H129V149H98Z" fill="#163c34" />
          <path d="M125 116H232V158H125Z" fill="#fff9e8" />
          <path d="M154 116V158M161 116V158" />
          <path d="M200 109L382 91V182L200 165Z" fill="#e36e3d" />
          <path
            d="M201 147L381 153V180L201 163Z"
            fill="url(#hatch)"
            stroke="none"
          />
          <path d="M217 121L345 109" stroke="#ffc292" strokeWidth="7" />
          <rect x="362" y="86" width="26" height="102" rx="9" fill="#165043" />
          <ellipse cx="386" cy="137" rx="13" ry="49" fill="#c4dacd" />
          <path d="M383 100Q395 121 390 151" stroke="white" strokeWidth="4" />
        </g>
        <path
          d="M254 174L172 318L188 322L261 199L315 316H332L270 173Z"
          fill="#195447"
        />
        <path d="M253 184V311H267V182" fill="#487c69" />
        <circle cx="261" cy="174" r="22" fill="#fff3d3" />
        <circle cx="261" cy="174" r="10" fill="#183f33" />
        <g transform="rotate(-4 240 300)">
          <rect
            x="100"
            y="281"
            width="270"
            height="43"
            rx="15"
            fill="#236052"
          />
          <path
            d="M183 286H371Q365 302 371 318H183Q167 301 183 286"
            fill="#fffae8"
          />
          <path d="M185 291H366V314H185Z" fill="url(#ruled)" stroke="none" />
          <path d="M123 284V321M130 284V322" stroke="#fae9b1" />
          <path d="M314 291V337L324 327L335 337V291" fill="#ed6e39" />
        </g>
        <rect x="83" y="325" width="331" height="38" rx="16" fill="#ec7e45" />
        <path d="M84 331H327Q344 344 327 357H84Q92 344 84 331" fill="#fff7dc" />
        <path d="M91 334H327V353H91Z" fill="url(#ruled)" stroke="none" />
        <path d="M378 327V361M387 327V361" stroke="#fff3d3" />
        {[
          [88, 146, 1],
          [162, 61, 0.7],
          [434, 214, 0.7],
          [66, 259, 0.5],
          [235, 93, 0.38],
          [458, 150, 0.4],
        ].map(([x, y, s]) => (
          <path
            key={x}
            transform={`translate(${x} ${y}) scale(${s})`}
            d="M0 -22Q2 -2 18 0Q2 2 0 22Q-2 2 -18 0Q-2 -2 0 -22Z"
            fill="#fff8de"
          />
        ))}
        <g transform="translate(394 245) rotate(-28)">
          <circle r="28" fill="#fff7dc" />
          <path d="M-27 -9C-81 -5 -58 8 0 8S81 -5 27 -9M-24 13Q0 18 24 13" />
        </g>
      </g>
    </svg>
  );
}
