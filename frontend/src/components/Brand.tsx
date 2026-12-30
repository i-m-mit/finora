import { ShieldCheck } from "lucide-react";
export function Logo() {
  return (
    <div className="logo">
      <svg
        width="37"
        height="40"
        viewBox="0 0 37 40"
        fill="currentColor"
        aria-hidden="true"
      >
        <path d="M2 2H36L28 10H2zm0 12H27L19 22H2zm0 12H15L2 39z" />
      </svg>
      Finora
    </div>
  );
}

// A deterministic, local illustration: line-engraved hills and a sunrise over water.
function Landscape() {
  return (
    <svg
      className="landscape"
      viewBox="0 0 560 470"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="sun" x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#f4dca2" />
          <stop offset="1" stopColor="#c99c5a" />
        </linearGradient>
        <linearGradient id="water" x2="0" y2="1">
          <stop stopColor="#294663" />
          <stop offset="1" stopColor="#101d35" />
        </linearGradient>
        <pattern
          id="lines"
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(30)"
        >
          <path
            d="M0 0V6"
            stroke="#c9ac78"
            strokeOpacity=".4"
            strokeWidth="1.2"
          />
        </pattern>
      </defs>
      <g fill="none" stroke="#d4b477" strokeWidth=".75">
        {[114, 125, 155, 190].map((r, i) => (
          <circle key={r} cx="321" cy="226" r={r} opacity={0.28 - i * 0.055} />
        ))}
        {Array.from({ length: 65 }, (_, i) => (
          <path
            key={i}
            transform={`rotate(${i * 2.81 - 90} 321 226)`}
            d={`M321 122v-${i % 4 === 0 ? 37 : 15}`}
            opacity=".38"
          />
        ))}
      </g>
      <circle cx="321" cy="226" r="91" fill="url(#sun)" />
      <g stroke="#f4deb0" strokeWidth="1.2" fill="none">
        <path d="M127 125q9 -1 13 5q3 -7 12 -9M157 107q6 0 9 4q4 -5 9 -5M178 135q5 -2 8 2q2 -5 8 -6" />
      </g>
      <path
        d="M0 190L80 167 124 191 190 176 254 209 294 219 336 203 348 207 390 180 465 204 560 166V300H0Z"
        fill="#41536a"
      />
      <path
        d="M0 190L80 167 124 191 190 176 254 209 294 219 336 203 348 207 390 180 465 204 560 166V300H0Z"
        fill="url(#lines)"
      />
      <path d="M0 140 Q50 151 109 184T235 219T380 253H0" fill="#263e58" />
      <path d="M560 140 Q480 151 424 201T265 255H560" fill="#213953" />
      <rect y="252" width="560" height="218" fill="url(#water)" />
      {Array.from({ length: 48 }, (_, i) => (
        <path
          key={i}
          d={`M${321 - (60 - i) * (0.75 + Math.sin(i * 72) * 0.55)} ${253 + i * 2.7}h${(60 - i) * (1.4 + Math.sin(i * 45) * 0.68)}`}
          stroke="#f1cd84"
          opacity={0.85 - i * 0.016}
          strokeWidth={i % 3 === 0 ? 2 : 1}
        />
      ))}
      {Array.from({ length: 90 }, (_, i) => (
        <path
          key={i}
          d={`M${(i * 113.2) % 560} ${255 + ((i * 7.83) % 122)}h${(i * 7) % 87}`}
          stroke="#9bafbf"
          strokeWidth=".6"
          opacity=".27"
        />
      ))}
      <path
        d="M0 183C94 196 129 262 237 276Q213 286 105 286L0 315Z"
        fill="#142b44"
      />
      <path
        d="M560 184C510 186 438 261 370 269Q392 276 476 273L560 293Z"
        fill="#172e47"
      />
      <path
        d="M0 243C106 279 122 336 329 372S493 398 560 455V470H0Z"
        fill="#101d35"
      />
      <path d="M560 270Q526 295 463 310T358 368L560 410Z" fill="#101d35" />
      {Array.from({ length: 25 }, (_, i) => (
        <g
          key={i}
          fill="none"
          stroke="#daba7d"
          strokeWidth=".8"
          opacity={0.74 - i * 0.026}
        >
          <path
            d={`M-10 ${240 + i * 7}C106 ${277 + i * 5} 122 ${336 + i * 5} 329 ${372 + i * 2}S493 ${398 + i * 6} 580 ${455 + i * 6}`}
          />
          <path
            d={`M570 ${263 + i * 5}Q526 ${295 + i * 7} 463 ${310 + i * 4}T${358 + i * 6} ${368 + i * 2}`}
          />
        </g>
      ))}
    </svg>
  );
}
export function Brand() {
  return (
    <aside className="brand">
      <Logo />
      <div className="pitch">
        <h2>
          Your personal
          <br />
          <em>digital accountant.</em>
        </h2>
      </div>
      <Landscape />
      <div className="secure">
        <ShieldCheck size={22} />
        <span>Private by design. Stored on your Mac.</span>
      </div>
    </aside>
  );
}
