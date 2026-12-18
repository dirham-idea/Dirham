// Two sets of hairlines run in from each wall (straight past the 1440px
// board, so they meet the edge on any screen width), curve toward the headline and stop
// short of the centre. Now and then a soft streak of light leaves the inner
// end of a line and glides out to its wall. The streak is a gradient stroke
// whose x1/x2 move along the line (SMIL), so it follows the curve exactly,
// and a mask fades it in from nothing at the inner end.
const LINES = 9;
const DUR = 14;
const STREAK = 260;

const leftStops = (
  <>
    <stop offset="0" stopColor="#ffb648" stopOpacity="0" />
    <stop offset=".07" stopColor="#ffb648" stopOpacity=".95" />
    <stop offset=".22" stopColor="#ff9f2a" stopOpacity=".6" />
    <stop offset="1" stopColor="#ff9f2a" stopOpacity="0" />
  </>
);
const rightStops = (
  <>
    <stop offset="0" stopColor="#ff9f2a" stopOpacity="0" />
    <stop offset=".78" stopColor="#ff9f2a" stopOpacity=".6" />
    <stop offset=".93" stopColor="#ffb648" stopOpacity=".95" />
    <stop offset="1" stopColor="#ffb648" stopOpacity="0" />
  </>
);

function lines() {
  const out: { d: string; left: boolean; i: number }[] = [];
  for (let i = 0; i < LINES; i++) {
    const y = 60 + i * 44;
    const ey = 300 + i * 10 + 40 + i * 4;
    out.push({ d: `M-1200 ${y} L-20 ${y} C 180 ${y}, 360 ${ey}, 540 ${ey}`, left: true, i });
    out.push({ d: `M2640 ${y} L1460 ${y} C 1260 ${y}, 1080 ${ey}, 900 ${ey}`, left: false, i });
  }
  return out;
}

function HeroFlowLines() {
  const all = lines();
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute top-0 left-1/2 -z-10 hidden h-[900px] w-[1440px] -translate-x-1/2 md:block"
    >
      <svg viewBox="0 0 1440 900" width="1440" height="900" className="absolute inset-0 overflow-visible">
        <defs>
          <linearGradient id="hf-gl" gradientUnits="userSpaceOnUse" x1="540" x2="-20" y1="0" y2="0">
            <stop offset="0" stopColor="#8a8f9c" stopOpacity="0" />
            <stop offset=".45" stopColor="#7a8090" stopOpacity=".35" />
            <stop offset="1" stopColor="#7a8090" stopOpacity=".75" />
          </linearGradient>
          <linearGradient id="hf-gr" gradientUnits="userSpaceOnUse" x1="900" x2="1460" y1="0" y2="0">
            <stop offset="0" stopColor="#8a8f9c" stopOpacity="0" />
            <stop offset=".45" stopColor="#7a8090" stopOpacity=".35" />
            <stop offset="1" stopColor="#7a8090" stopOpacity=".75" />
          </linearGradient>
          <linearGradient id="hf-fl" gradientUnits="userSpaceOnUse" x1="540" x2="300" y1="0" y2="0">
            <stop offset="0" stopColor="#000" />
            <stop offset="1" stopColor="#fff" />
          </linearGradient>
          <linearGradient id="hf-fr" gradientUnits="userSpaceOnUse" x1="900" x2="1140" y1="0" y2="0">
            <stop offset="0" stopColor="#000" />
            <stop offset="1" stopColor="#fff" />
          </linearGradient>
          <mask id="hf-ml" maskUnits="userSpaceOnUse" x="-60" y="-60" width="660" height="1020">
            <rect x="-60" y="-60" width="660" height="1020" fill="url(#hf-fl)" />
          </mask>
          <mask id="hf-mr" maskUnits="userSpaceOnUse" x="840" y="-60" width="660" height="1020">
            <rect x="840" y="-60" width="660" height="1020" fill="url(#hf-fr)" />
          </mask>
          {all.map(({ left, i }) => {
            const from = left ? 600 : 840 - STREAK;
            const to = left ? -20 - STREAK : 1460;
            const begin = `${-((i * 3.7 + (left ? 0 : 1.3)) % DUR)}s`;
            const spline = { calcMode: "spline", keyTimes: "0;.6;1", keySplines: ".65 0 .35 1;0 0 1 1" };
            return (
              <linearGradient
                key={`g${left ? "l" : "r"}${i}`}
                id={`hf-s${left ? "l" : "r"}${i}`}
                gradientUnits="userSpaceOnUse"
                x1={from}
                x2={from + STREAK}
                y1="0"
                y2="0"
              >
                {left ? leftStops : rightStops}
                <animate attributeName="x1" values={`${from};${to};${to}`} dur={`${DUR}s`} begin={begin} repeatCount="indefinite" {...spline} />
                <animate attributeName="x2" values={`${from + STREAK};${to + STREAK};${to + STREAK}`} dur={`${DUR}s`} begin={begin} repeatCount="indefinite" {...spline} />
              </linearGradient>
            );
          })}
        </defs>

        {all.map(({ d, left, i }) => (
          <path key={`p${left ? "l" : "r"}${i}`} d={d} fill="none" strokeWidth={1.2} stroke={`url(#hf-g${left ? "l" : "r"})`} />
        ))}
        <g className="motion-reduce:hidden">
          {all.map(({ d, left, i }) => (
            <path
              key={`s${left ? "l" : "r"}${i}`}
              d={d}
              fill="none"
              strokeWidth={2.2}
              strokeLinecap="round"
              stroke={`url(#hf-s${left ? "l" : "r"}${i})`}
              mask={`url(#hf-m${left ? "l" : "r"})`}
              opacity={0}
              style={{ filter: "drop-shadow(0 0 6px rgba(255,150,20,.6))" }}
            >
              <animate
                attributeName="opacity"
                values="0;1;1;0;0"
                keyTimes="0;.22;.44;.6;1"
                calcMode="spline"
                keySplines=".4 0 .6 1;0 0 1 1;.4 0 .6 1;0 0 1 1"
                dur={`${DUR}s`}
                begin={`${-((i * 3.7 + (left ? 0 : 1.3)) % DUR)}s`}
                repeatCount="indefinite"
              />
            </path>
          ))}
        </g>
      </svg>
    </div>
  );
}

export default HeroFlowLines;
