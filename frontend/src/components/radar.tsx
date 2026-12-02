"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Decorative radar. The beam is advanced by requestAnimationFrame (not CSS), turns clockwise, and
 * "discovers" targets at random positions the moment it passes them. Discoveries fade out after a
 * while and are replaced by new random ones, so the picture never repeats.
 */
const PERIOD_MS = 30000; // one full clockwise turn (12 degrees per second)
const FADE_IN_MS = 300;
const HOLD_DEG = 14; // a target stays fully lit until the beam is this far past it
const GONE_DEG = 50; // ...and has faded out completely once the beam is this far past it
const MAX_TARGETS = 7; // on screen or waiting at once
const SPAWN_MIN_MS = 700; // a new target is armed every 0.7 to 1.7 seconds
const SPAWN_JITTER_MS = 1000;

const smooth = (x: number) => x * x * (3 - 2 * x); // smoothstep ease in/out
const easeOut = (x: number) => 1 - (1 - x) ** 3;

/** Degrees the beam has travelled clockwise beyond a target (0 right as it hits, grows afterwards). */
const pastBeam = (beam: number, target: number) => (beam - target + 360) % 360;
const NORMAL = [
  "GET /users/{id}",
  "POST /login",
  "GET /orders/{id}",
  "PUT /profile",
  "GET /invoices",
  "POST /upload",
  "GET /health",
  "DELETE /sessions",
];
const ALERTS = ["BOLA · high", "no auth", "JWT alg=none", "mass assignment", "missing 429"];
const TONES = ["bg-cyan-300", "bg-emerald-300", "bg-violet-300", "bg-sky-300"];

type Target = {
  id: number;
  angle: number; // degrees clockwise from 12 o'clock
  r: number; // 0..1 of the radar radius
  label: string;
  alert: boolean;
  tone: string;
  foundAt: number | null;
};

const pick = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)];

function makeTarget(id: number, angle: number): Target {
  const alert = Math.random() < 0.3;
  return {
    id,
    angle,
    r: 0.2 + Math.random() * 0.68,
    label: alert ? pick(ALERTS) : pick(NORMAL),
    alert,
    tone: alert ? "bg-rose-400" : pick(TONES),
    foundAt: null,
  };
}

export function Radar() {
  const sweepRef = useRef<HTMLDivElement>(null);
  const slots = useRef<Target[]>([]);
  const els = useRef(new Map<number, HTMLDivElement>());
  const [visible, setVisible] = useState<Target[]>([]);

  useEffect(() => {
    let nextId = 0;
    slots.current = [];
    let nextSpawn = performance.now() + 500; // first target almost immediately
    const start = performance.now();
    let prev = 0;
    let frame = 0;

    const sync = () => setVisible(slots.current.filter((t) => t.foundAt !== null).map((t) => ({ ...t })));

    const tick = (now: number) => {
      const angle = (((now - start) % PERIOD_MS) / PERIOD_MS) * 360;
      if (sweepRef.current) sweepRef.current.style.transform = `rotate(${angle}deg)`;

      let changed = false;

      // Arm one new target at a time, a little ahead of the beam, so discoveries arrive gradually.
      if (now >= nextSpawn && slots.current.length < MAX_TARGETS) {
        slots.current.push(makeTarget(nextId++, (angle + 10 + Math.random() * 50) % 360));
        nextSpawn = now + SPAWN_MIN_MS + Math.random() * SPAWN_JITTER_MS;
      }

      for (const t of slots.current) {
        if (t.foundAt !== null) continue;
        const crossed = prev <= angle ? t.angle > prev && t.angle <= angle : t.angle > prev || t.angle <= angle;
        if (crossed) {
          t.foundAt = now;
          changed = true;
        }
      }
      const alive = slots.current.filter((t) => t.foundAt === null || pastBeam(angle, t.angle) <= GONE_DEG);
      if (alive.length !== slots.current.length) {
        slots.current.filter((t) => !alive.includes(t)).forEach((t) => els.current.delete(t.id));
        slots.current = alive;
        changed = true;
      }
      prev = angle;

      if (changed) sync();

      // Per-frame blip look: pop in, then fade out near the end of its life; a soft ring pulses meanwhile.
      for (const t of slots.current) {
        if (t.foundAt === null) continue;
        const el = els.current.get(t.id);
        if (!el) continue;
        const age = now - t.foundAt;
        // Visibility follows the beam: fully lit as it hits, fading as the beam moves away from the target.
        const fadeOut = smooth(Math.max(0, Math.min(1, (pastBeam(angle, t.angle) - HOLD_DEG) / (GONE_DEG - HOLD_DEG))));
        const popIn = easeOut(Math.min(1, age / FADE_IN_MS));
        el.style.opacity = String(popIn * (1 - fadeOut));
        el.style.transform = `translate3d(-50%, -50%, 0) scale(${(0.5 + 0.5 * popIn) * (1 - 0.15 * fadeOut)})`;
        const ring = el.firstElementChild as HTMLElement | null;
        if (ring) {
          const p = easeOut((age % 1600) / 1600);
          ring.style.transform = `scale(${0.6 + p * 2.2})`;
          ring.style.opacity = String(0.6 * (1 - p) * (1 - fadeOut));
        }
      }
      frame = requestAnimationFrame(tick);
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <div className="flex w-full max-w-[min(80%,calc(100vh-11rem))] flex-col">
      <div aria-hidden className="relative aspect-square w-full">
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
          {/* Beam: rotated every frame by the loop above; positive rotation is clockwise. */}
          <div
            ref={sweepRef}
            className="absolute inset-0 origin-center rounded-full blur-[0.6px] will-change-transform [backface-visibility:hidden] [background:conic-gradient(from_0deg,transparent_0deg,transparent_190deg,rgb(34_211_238/0.025)_235deg,rgb(99_102_241/0.10)_285deg,rgb(129_140_248/0.28)_330deg,rgb(129_140_248/0.5)_360deg)]"
          >
            <div className="absolute top-0 left-1/2 h-1/2 w-0.5 -translate-x-1/2 bg-linear-to-t from-white/90 via-indigo-300/60 to-transparent" />
          </div>
          <div className="absolute top-1/2 left-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow-[0_0_18px_6px_rgb(129_140_248/0.7)]" />
        </div>

        {visible.map((t) => {
          const rad = (t.angle * Math.PI) / 180;
          return (
            <div
              key={t.id}
              ref={(el) => {
                if (el) els.current.set(t.id, el);
              }}
              className="absolute opacity-0"
              style={{ left: `${50 + t.r * 50 * Math.sin(rad)}%`, top: `${50 - t.r * 50 * Math.cos(rad)}%` }}
            >
              <span className={`absolute -inset-2 rounded-full ${t.tone}`} />
              <span
                className={`relative block size-3 rounded-full ${t.tone} ${t.alert ? "shadow-[0_0_14px_4px_rgb(251_113_133/0.6)]" : ""}`}
              />
              <span
                className={`absolute top-3 left-3 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-[11px] backdrop-blur-sm ${
                  t.alert ? "border-rose-400/40 bg-rose-500/15 text-rose-200" : "border-white/10 bg-white/5 text-white/70"
                }`}
              >
                {t.label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
