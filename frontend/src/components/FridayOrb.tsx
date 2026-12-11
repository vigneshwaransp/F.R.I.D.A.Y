import React from 'react';
import { motion } from 'framer-motion';
import type { AssistantState } from '../types/friday';

interface FridayOrbProps {
  state: AssistantState;
  audioLevel: number;
  onClick?: () => void;
}

const STATE_PALETTE: Record<
  AssistantState,
  { core: string; accent: string; secondary: string; glow: string; statusText: string }
> = {
  idle: {
    core: '#67e8f9',
    accent: '#00e5ff',
    secondary: '#0284c7',
    glow: 'rgba(0, 229, 255, 0.42)',
    statusText: 'ARC CORE ONLINE · STANDBY',
  },
  listening: {
    core: '#bae6fd',
    accent: '#38bdf8',
    secondary: '#00e5ff',
    glow: 'rgba(56, 189, 248, 0.72)',
    statusText: 'VOICE CAPTURE ACTIVE',
  },
  thinking: {
    core: '#c7d2fe',
    accent: '#818cf8',
    secondary: '#22d3ee',
    glow: 'rgba(129, 140, 248, 0.7)',
    statusText: 'NEURAL REASONING · GROQ',
  },
  speaking: {
    core: '#e0f2fe',
    accent: '#00f5ff',
    secondary: '#38bdf8',
    glow: 'rgba(0, 245, 255, 0.85)',
    statusText: 'VOCAL SYNTHESIS · FISH AUDIO',
  },
  stopped: {
    core: '#fecdd3',
    accent: '#f43f5e',
    secondary: '#e11d48',
    glow: 'rgba(244, 63, 94, 0.7)',
    statusText: 'EMERGENCY HALT ENGAGED',
  },
};

export const FridayOrb: React.FC<FridayOrbProps> = ({ state, audioLevel, onClick }) => {
  const pal = STATE_PALETTE[state];
  const reactiveBoost =
    state === 'listening'
      ? Math.min(0.14, audioLevel * 0.22)
      : state === 'speaking'
      ? 0.07
      : 0;

  const coils = Array.from({ length: 10 }, (_, i) => i * 36);
  const ticks = Array.from({ length: 60 }, (_, i) => i * 6);
  const radialBars = Array.from({ length: 40 }, (_, i) => i * 9);

  return (
    <div className="relative flex flex-col items-center justify-center select-none w-full">
      {/* Subtle HUD corner framing */}
      <div className="pointer-events-none absolute inset-2">
        <span className="absolute top-0 left-0 w-3 h-3 border-t border-l border-cyan-400/40" />
        <span className="absolute top-0 right-0 w-3 h-3 border-t border-r border-cyan-400/40" />
        <span className="absolute bottom-0 left-0 w-3 h-3 border-b border-l border-cyan-400/40" />
        <span className="absolute bottom-0 right-0 w-3 h-3 border-b border-r border-cyan-400/40" />
      </div>

      {/* Main Arc Reactor Assembly */}
      <button
        type="button"
        onClick={onClick}
        title="Click to toggle Push-to-Talk or interrupt speech"
        className="relative w-60 h-60 flex items-center justify-center rounded-full focus:outline-none cursor-pointer group"
      >
        {/* Volumetric Plasma Bloom */}
        <motion.div
          animate={{
            scale: state === 'speaking' ? [1, 1.12, 1.03] : 1 + reactiveBoost,
            opacity: state === 'idle' ? 0.55 : 0.92,
          }}
          transition={{
            duration: state === 'speaking' ? 0.85 : 0.2,
            repeat: state === 'speaking' ? Infinity : 0,
            ease: 'easeInOut',
          }}
          className="absolute inset-2 rounded-full blur-3xl pointer-events-none"
          style={{
            background: `radial-gradient(circle, ${pal.glow} 0%, rgba(14,165,233,0.14) 55%, transparent 78%)`,
          }}
        />

        {/* Layer 1: Precision Degree Calibration Ring + Radial Audio Spokes */}
        <svg viewBox="0 0 320 320" className="absolute inset-0 w-full h-full">
          <defs>
            <radialGradient id="arcPlasma" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
              <stop offset="32%" stopColor={pal.core} stopOpacity="0.88" />
              <stop offset="68%" stopColor={pal.accent} stopOpacity="0.32" />
              <stop offset="100%" stopColor={pal.secondary} stopOpacity="0" />
            </radialGradient>
            <linearGradient id="coilMetal" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#1e3a5f" />
              <stop offset="50%" stopColor="#0f172a" />
              <stop offset="100%" stopColor="#082f49" />
            </linearGradient>
          </defs>

          {/* Outer hairline orbit */}
          <circle
            cx="160"
            cy="160"
            r="150"
            fill="none"
            stroke={pal.accent}
            strokeOpacity="0.22"
            strokeWidth="1"
          />

          {/* 60 precision reticle ticks */}
          {ticks.map((deg) => {
            const major = deg % 30 === 0;
            const r1 = major ? 136 : 140;
            const r2 = 146;
            const rad = (deg * Math.PI) / 180;
            return (
              <line
                key={deg}
                x1={160 + r1 * Math.cos(rad)}
                y1={160 + r1 * Math.sin(rad)}
                x2={160 + r2 * Math.cos(rad)}
                y2={160 + r2 * Math.sin(rad)}
                stroke={pal.accent}
                strokeOpacity={major ? 0.65 : 0.25}
                strokeWidth={major ? 1.6 : 0.9}
              />
            );
          })}

          {/* 40 Audio-reactive perimeter frequency spokes */}
          {radialBars.map((deg, idx) => {
            const rad = (deg * Math.PI) / 180;
            const waveAmp =
              state === 'speaking'
                ? 5 + ((idx * 7) % 10)
                : state === 'listening'
                ? Math.max(2, audioLevel * 18 * (0.5 + ((idx % 3) * 0.3)))
                : state === 'thinking'
                ? 4 + (idx % 4)
                : 1.5;
            const rStart = 126;
            const rEnd = rStart + waveAmp;
            return (
              <line
                key={deg}
                x1={160 + rStart * Math.cos(rad)}
                y1={160 + rStart * Math.sin(rad)}
                x2={160 + rEnd * Math.cos(rad)}
                y2={160 + rEnd * Math.sin(rad)}
                stroke={pal.core}
                strokeOpacity={state === 'idle' ? 0.22 : 0.8}
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            );
          })}
        </svg>

        {/* Layer 2: Rotating Toroidal Induction Coils (Iconic Stark Reactor Ring) */}
        <motion.svg
          viewBox="0 0 320 320"
          className="absolute inset-0 w-full h-full"
          animate={{ rotate: 360 }}
          transition={{
            duration: state === 'thinking' ? 7 : state === 'speaking' ? 14 : 32,
            repeat: Infinity,
            ease: 'linear',
          }}
        >
          {/* Containment Chassis Ring */}
          <circle
            cx="160"
            cy="160"
            r="108"
            fill="none"
            stroke="#0f172a"
            strokeWidth="22"
          />
          <circle
            cx="160"
            cy="160"
            r="119"
            fill="none"
            stroke={pal.accent}
            strokeOpacity="0.45"
            strokeWidth="1.2"
          />
          <circle
            cx="160"
            cy="160"
            r="97"
            fill="none"
            stroke={pal.accent}
            strokeOpacity="0.55"
            strokeWidth="1.5"
          />

          {/* 10 Electromagnetic Copper/Cyan Coil Blocks */}
          {coils.map((deg) => (
            <g key={deg} transform={`rotate(${deg} 160 160)`}>
              <rect
                x="151"
                y="40"
                width="18"
                height="24"
                rx="3"
                fill="url(#coilMetal)"
                stroke={pal.accent}
                strokeOpacity="0.85"
                strokeWidth="1.3"
              />
              {/* Glowing induction filament inside each coil */}
              <line
                x1="155"
                y1="46"
                x2="165"
                y2="46"
                stroke={pal.core}
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <line
                x1="155"
                y1="52"
                x2="165"
                y2="52"
                stroke={pal.accent}
                strokeWidth="1.8"
                strokeLinecap="round"
              />
              <line
                x1="155"
                y1="58"
                x2="165"
                y2="58"
                stroke={pal.core}
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </g>
          ))}
        </motion.svg>

        {/* Layer 3: Counter-Rotating Holographic Aperture & Tri-Arc */}
        <motion.svg
          viewBox="0 0 320 320"
          className="absolute inset-0 w-full h-full"
          animate={{ rotate: -360 }}
          transition={{
            duration: state === 'thinking' ? 4.5 : 18,
            repeat: Infinity,
            ease: 'linear',
          }}
        >
          <circle
            cx="160"
            cy="160"
            r="84"
            fill="none"
            stroke={pal.accent}
            strokeOpacity="0.7"
            strokeWidth="2.5"
            strokeDasharray="46 18 14 18"
          />
          <circle
            cx="160"
            cy="160"
            r="72"
            fill="none"
            stroke={pal.core}
            strokeOpacity="0.45"
            strokeWidth="1.2"
            strokeDasharray="24 14"
          />
          {/* Inner triangular Stark-style energy bracket */}
          <polygon
            points="160,104 209,188 111,188"
            fill="none"
            stroke={pal.core}
            strokeOpacity="0.28"
            strokeWidth="1.2"
          />
        </motion.svg>

        {/* Layer 4: Luminous Plasma Nucleus */}
        <motion.div
          animate={{ scale: 1 + reactiveBoost }}
          transition={{ type: 'spring', stiffness: 280, damping: 20 }}
          className="relative w-28 h-28 rounded-full flex flex-col items-center justify-center border border-cyan-300/60 bg-slate-950/90 shadow-[0_0_42px_rgba(0,229,255,0.45),inset_0_0_24px_rgba(34,211,238,0.35)]"
        >
          <div
            className="absolute inset-2 rounded-full opacity-55 reactor-pulse pointer-events-none"
            style={{
              background: `radial-gradient(circle, ${pal.core}55 0%, ${pal.accent}22 55%, transparent 75%)`,
            }}
          />
          <span className="relative font-display text-xs tracking-[0.32em] font-bold text-white drop-shadow-[0_0_8px_rgba(103,232,249,0.9)]">
            FRIDAY
          </span>
          <span
            className="relative font-mono-tech text-[9px] uppercase tracking-[0.22em] mt-1 font-semibold"
            style={{ color: pal.core }}
          >
            {state}
          </span>
        </motion.div>
      </button>

      {/* Crisp Status Telemetry Pill */}
      <div className="mt-1 flex items-center gap-2 px-3 py-1 rounded-full bg-slate-950/80 border border-cyan-400/25">
        <span
          className="w-1.5 h-1.5 rounded-full animate-pulse"
          style={{ backgroundColor: pal.accent, boxShadow: `0 0 8px ${pal.accent}` }}
        />
        <span className="font-mono-tech text-[10px] tracking-[0.2em] text-cyan-200/90 uppercase whitespace-nowrap">
          {pal.statusText}
        </span>
      </div>
    </div>
  );
};
