import React from 'react';

/**
 * Fixed, non-interactive SVG fractal-noise overlay at 3% opacity
 * so the #F7F5F0 canvas reads like heavy cotton paper.
 */
export function PaperGrainOverlay() {
  return (
    <svg
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-50 h-full w-full opacity-[0.03] mix-blend-multiply"
    >
      <filter id="briefready-paper-grain">
        <feTurbulence
          type="fractalNoise"
          baseFrequency="0.8"
          numOctaves="3"
          stitchTiles="stitch"
        />
        <feColorMatrix type="saturate" values="0" />
      </filter>
      <rect width="100%" height="100%" filter="url(#briefready-paper-grain)" />
    </svg>
  );
}

/**
 * Minimalist monochrome line-art fountain pen + ruled lines spot illustration
 * anchored in the empty textarea; fades out smoothly once the user types.
 */
export function EmptyComposerSpotArt({ visible }) {
  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute right-4 bottom-3.5 flex items-end gap-2 transition-all duration-300 ease-out ${
        visible ? 'translate-y-0 scale-100 opacity-50' : 'translate-y-1 scale-95 opacity-0'
      }`}
    >
      <svg
        width="44"
        height="40"
        viewBox="0 0 44 40"
        fill="none"
        className="text-subtle"
      >
        {/* Ruled sheet lines */}
        <path
          d="M5 33H24M5 27H17"
          stroke="currentColor"
          strokeWidth="1.2"
          strokeLinecap="round"
        />
        {/* Fountain pen nib */}
        <path
          d="M27.5 29.5L29 22L37.5 7.5C38.1 6.5 39.4 6.2 40.3 6.8C41.2 7.4 41.5 8.7 40.9 9.6L32.4 24.1L27.5 29.5Z"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinejoin="round"
        />
        <path
          d="M27.5 29.5L31.4 22.9"
          stroke="currentColor"
          strokeWidth="1.1"
          strokeLinecap="round"
        />
        <circle cx="32.8" cy="20.4" r="1" fill="currentColor" />
      </svg>
    </div>
  );
}

/**
 * Wireframe document SVG with a thin sweeping horizontal scan line,
 * morphing placeholder lines into crisp structured bullet rows while loading.
 */
export function ScanningDocumentLoader() {
  return (
    <svg
      width="56"
      height="60"
      viewBox="0 0 56 60"
      fill="none"
      aria-hidden="true"
      className="shrink-0 text-ink"
    >
      {/* Document outline */}
      <path
        d="M11 6H35L45 16V52C45 53.1 44.1 54 43 54H11C9.9 54 9 53.1 9 52V8C9 6.9 9.9 6 11 6Z"
        fill="#FFFFFF"
        stroke="#D6D0C4"
        strokeWidth="1.3"
      />
      <path
        d="M35 6V16H45"
        stroke="#D6D0C4"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />

      {/* Wavy placeholder lines morphing into crisp bullet rows */}
      <g className="animate-scan-row-1">
        <circle cx="15.5" cy="24" r="1.5" fill="#166534" />
        <line
          x1="19.5"
          y1="24"
          x2="38"
          y2="24"
          stroke="#1C1917"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>

      <g className="animate-scan-row-2">
        <circle cx="15.5" cy="33" r="1.5" fill="#92400E" />
        <line
          x1="19.5"
          y1="33"
          x2="35"
          y2="33"
          stroke="#57534E"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>

      <g className="animate-scan-row-3">
        <circle cx="15.5" cy="42" r="1.5" fill="#9F1239" />
        <line
          x1="19.5"
          y1="42"
          x2="31"
          y2="42"
          stroke="#78716C"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>

      {/* Horizontal scan line */}
      <g className="animate-scan-line">
        <line
          x1="7"
          y1="9"
          x2="47"
          y2="9"
          stroke="#1C1917"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
        <rect x="9" y="9" width="36" height="5" fill="url(#scan-glow)" opacity="0.22" />
      </g>

      <defs>
        <linearGradient id="scan-glow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#1C1917" />
          <stop offset="100%" stopColor="#1C1917" stopOpacity="0" />
        </linearGradient>
      </defs>
    </svg>
  );
}

/**
 * Tiny circular SVG progress ring paired with the 0 / 5000 counter.
 */
export function CharacterMeterRing({ count, max }) {
  const radius = 6.5;
  const circumference = 2 * Math.PI * radius;
  const ratio = Math.min(1, Math.max(0, count / max));
  const offset = circumference * (1 - ratio);

  let strokeColor = '#1C1917';
  if (ratio >= 0.96) {
    strokeColor = '#9F1239';
  } else if (ratio >= 0.8) {
    strokeColor = '#92400E';
  }

  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 18 18"
      aria-hidden="true"
      className="-rotate-90 shrink-0"
    >
      <circle
        cx="9"
        cy="9"
        r={radius}
        fill="none"
        stroke="#E6E2D8"
        strokeWidth="2"
      />
      <circle
        cx="9"
        cy="9"
        r={radius}
        fill="none"
        stroke={strokeColor}
        strokeWidth="2"
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={offset}
        className="transition-[stroke-dashoffset,stroke] duration-200 ease-out"
      />
    </svg>
  );
}

/**
 * Custom inline SVG micro-icons for Confirmed, Unclear, and Missing status badges.
 */
export function StatusMicroIcon({ status, className = 'h-3 w-3' }) {
  if (status === 'confirmed') {
    return (
      <svg viewBox="0 0 14 14" fill="none" aria-hidden="true" className={className}>
        <circle cx="7" cy="7" r="5.5" stroke="currentColor" strokeWidth="1.35" />
        <path
          d="M4.5 7.2L6.2 8.9L9.6 5.2"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (status === 'unclear') {
    return (
      <svg viewBox="0 0 14 14" fill="none" aria-hidden="true" className={className}>
        <circle cx="7" cy="7" r="5.5" stroke="currentColor" strokeWidth="1.35" />
        <path
          d="M5.6 5.5C5.6 4.7 6.2 4.2 7 4.2C7.8 4.2 8.4 4.7 8.4 5.4C8.4 6.1 7.8 6.4 7.3 6.7C7 6.9 7 7.2 7 7.6"
          stroke="currentColor"
          strokeWidth="1.3"
          strokeLinecap="round"
        />
        <circle cx="7" cy="9.6" r="0.75" fill="currentColor" />
      </svg>
    );
  }

  return (
    <svg viewBox="0 0 14 14" fill="none" aria-hidden="true" className={className}>
      <circle
        cx="7"
        cy="7"
        r="5.5"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeDasharray="2.2 1.8"
      />
      <path
        d="M5 7H9"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </svg>
  );
}
