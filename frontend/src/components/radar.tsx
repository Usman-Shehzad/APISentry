/** Decorative animated radar: rings, a beam sweeping clockwise, and pulsing blips (some are "findings"). */
const BLIPS = [
  { x: 68, y: 26, tone: "bg-cyan-300", label: "GET /users/{id}", delay: "0s" },
  { x: 30, y: 38, tone: "bg-emerald-300", label: "POST /login", delay: "-0.8s" },
  { x: 74, y: 64, tone: "bg-rose-400", label: "BOLA · high", delay: "-1.6s", alert: true },
  { x: 38, y: 72, tone: "bg-amber-300", label: "no auth", delay: "-2.2s" },
  { x: 55, y: 48, tone: "bg-violet-300", label: "", delay: "-1.2s" },
  { x: 22, y: 60, tone: "bg-cyan-300", label: "", delay: "-0.4s" },
];

export function Radar() {
  return (
    <div aria-hidden className="relative aspect-square w-full max-w-[min(46rem,64vh)]">
      <div className="absolute inset-0 rounded-full bg-indigo-500/10 blur-3xl" />
      <div className="absolute inset-0 overflow-hidden rounded-full border border-white/15 bg-[radial-gradient(circle,rgb(99_102_241/0.14),transparent_70%)]">
        {[0.75, 0.5, 0.25].map((s) => (
          <div
            key={s}
            className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/10"
            style={{ width: `${s * 100}%`, height: `${s * 100}%` }}
          />
        ))}
        <div className="absolute top-0 left-1/2 h-full w-px bg-white/10" />
        <div className="absolute top-1/2 left-0 h-px w-full bg-white/10" />
        {/* Sweep: positive rotation is clockwise; the bright edge leads, the trail fades behind it. */}
        <div className="animate-sweep absolute inset-0 origin-center rounded-full [background:conic-gradient(from_0deg,transparent_0deg,transparent_240deg,rgb(34_211_238/0.06)_300deg,rgb(129_140_248/0.55)_360deg)]" >
          {/* Bright leading edge: the beam turns clockwise and this edge leads. */}
          <div className="absolute top-0 left-1/2 h-1/2 w-0.5 -translate-x-1/2 bg-linear-to-t from-white/90 via-indigo-300/60 to-transparent" />
        </div>
        <div className="absolute top-1/2 left-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow-[0_0_18px_6px_rgb(129_140_248/0.7)]" />
      </div>

      {BLIPS.map((b) => (
        <div key={`${b.x}-${b.y}`} className="absolute" style={{ left: `${b.x}%`, top: `${b.y}%` }}>
          <span
            className={`animate-ping-soft absolute -inset-1.5 rounded-full ${b.tone} opacity-60`}
            style={{ animationDelay: b.delay }}
          />
          <span className={`relative block size-3 rounded-full ${b.tone} ${b.alert ? "shadow-[0_0_14px_4px_rgb(251_113_133/0.6)]" : ""}`} />
          {b.label && (
            <span
              className={`absolute top-3 left-3 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-[11px] backdrop-blur-sm ${
                b.alert ? "border-rose-400/40 bg-rose-500/15 text-rose-200" : "border-white/10 bg-white/5 text-white/70"
              }`}
            >
              {b.label}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
