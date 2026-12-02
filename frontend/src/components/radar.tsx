"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Decorative radar. The beam is advanced by requestAnimationFrame (not CSS), turns clockwise, and
 * "discovers" targets at random positions the moment it passes them. Discoveries fade out after a
 * while and are replaced by new random ones, so the picture never repeats.
 */
const PERIOD_MS = 16000; // one full clockwise turn
const LIFETIME_MS = 22000; // how long a discovery stays on screen
const SLOTS = 8;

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

function makeTarget(id: number): Target {
  const alert = Math.random() < 0.3;
  return {
    id,
    angle: Math.random() * 360,
    r: 0.2 + Math.random() * 0.68,
    label: alert ? pick(ALERTS) : pick(NORMAL),
    alert,
    tone: alert ? "bg-rose-400" : pick(TONES),
    foundAt: null,
  };
}

type LogLine = { id: number; text: string; alert: boolean };

export function Radar() {
  const sweepRef = useRef<HTMLDivElement>(null);
  const slots = useRef<Target[]>([]);
  const els = useRef(new Map<number, HTMLDivElement>());
  const [visible, setVisible] = useState<Target[]>([]);
  const [log, setLog] = useState<LogLine[]>([]);

  useEffect(() => {
    let nextId = 0;
    slots.current = Array.from({ length: SLOTS }, () => makeTarget(nextId++));
    const start = performance.now();
    let prev = 0;
    let frame = 0;

    const sync = () => setVisible(slots.current.filter((t) => t.foundAt !== null).map((t) => ({ ...t })));

    const tick = (now: number) => {
      const angle = (((now - start) % PERIOD_MS) / PERIOD_MS) * 360;
      if (sweepRef.current) sweepRef.current.style.transform = `rotate(${angle}deg)`;

      let changed = false;
      const found: Target[] = [];
      slots.current.forEach((t, i) => {
        if (t.foundAt === null) {
          const crossed = prev <= angle ? t.angle > prev && t.angle <= angle : t.angle > prev || t.angle <= angle;
          if (crossed) {
            t.foundAt = now;
            found.push(t);
            changed = true;
          }
        } else if (now - t.foundAt > LIFETIME_MS) {
          slots.current[i] = makeTarget(nextId++); // replaced by a new random, undiscovered target
          els.current.delete(t.id);
          changed = true;
        }
      });
      prev = angle;

      if (found.length) {
        setLog((l) =>
          [...found.map((t) => ({ id: t.id, text: t.alert ? `Suspected: ${t.label}` : `Discovered ${t.label}`, alert: t.alert })), ...l].slice(0, 4),
        );
      }
      if (changed) sync();

      // Per-frame blip look: pop in, then fade out near the end of its life; a soft ring pulses meanwhile.
      for (const t of slots.current) {
        if (t.foundAt === null) continue;
        const el = els.current.get(t.id);
        if (!el) continue;
        const age = now - t.foundAt;
        const fadeOut = Math.max(0, Math.min(1, (age - (LIFETIME_MS - 3000)) / 3000));
        const popIn = Math.min(1, age / 800);
        el.style.opacity = String(popIn * (1 - fadeOut));
        el.style.transform = `translate(-50%, -50%) scale(${0.4 + 0.6 * popIn})`;
        const ring = el.firstElementChild as HTMLElement | null;
        if (ring) {
          const p = (age % 3600) / 3600;
          ring.style.transform = `scale(${0.6 + p * 2.4})`;
          ring.style.opacity = String(0.65 * (1 - p));
        }
      }
      frame = requestAnimationFrame(tick);
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <div className="flex w-full max-w-[min(46rem,58vh)] flex-col gap-5">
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
            className="absolute inset-0 origin-center rounded-full will-change-transform [background:conic-gradient(from_0deg,transparent_0deg,transparent_240deg,rgb(34_211_238/0.06)_300deg,rgb(129_140_248/0.55)_360deg)]"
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

      {/* Live scan log: one line per discovery, newest first. */}
      <ul aria-live="off" className="flex min-h-[5.5rem] flex-col gap-1.5 font-mono text-xs">
        {log.map((l, i) => (
          <li
            key={l.id}
            className={`flex items-center gap-2 ${l.alert ? "text-rose-300" : "text-indigo-200/70"}`}
            style={{ opacity: 1 - i * 0.22 }}
          >
            <span className={`size-1.5 rounded-full ${l.alert ? "bg-rose-400" : "bg-emerald-400"}`} />
            {l.text}
          </li>
        ))}
      </ul>
    </div>
  );
}
