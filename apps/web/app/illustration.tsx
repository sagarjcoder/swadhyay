export function Collision() {
  return (
    <svg
      viewBox="0 0 430 150"
      aria-hidden="true"
      className="mx-auto w-full max-w-[430px]"
    >
      <g
        fill="none"
        stroke="#203848"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M5 131H425" stroke="#d2d0c4" strokeWidth="2" />
        <path d="M49 98V33Q49 25 57 25H176Q184 25 184 33V98" fill="#a9c9d2" />
        <path d="M192 99V48H222L246 77V99" fill="#ff9a58" />
        <path d="M201 56H219L235 76H201Z" fill="#fffcf2" />
        <path d="M201 85H208M43 98H251V110H43Z" fill="#203848" />
        <path d="M21 51H72M8 65H59M27 79H84" stroke="#fffdf7" strokeWidth="6" />
        <path d="M20 51H71M7 65H58M26 79H83" strokeWidth="2" />
        {[86, 205].map((x) => (
          <g key={x}>
            <circle cx={x} cy="112" r="19" fill="#203848" stroke="#fffdf7" />
            <circle cx={x} cy="112" r="8" fill="#fffdf7" />
          </g>
        ))}
        <circle cx="295" cy="106" r="25" />
        <circle cx="379" cy="106" r="25" />
        <path
          d="M295 106L316 66H365L339 106H379L365 66M339 106L316 66M365 66L360 54M349 54H370M316 66L320 50H304Q294 50 298 60"
          stroke="#db5c24"
          strokeWidth="4"
        />
        <path d="M341 106L349 116H355M390 64H412M403 77H423" />
        <path
          d="M257 81L246 62M264 76L267 46M275 80L287 64"
          stroke="#db5c24"
          strokeWidth="4"
        />
      </g>
    </svg>
  );
}
