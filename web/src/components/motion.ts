import { useCallback, useEffect, useRef, useState } from 'react';

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

/** Reads a duration token such as --dur-draw from tokens.css so JS-driven charts share the CSS value. */
function tokenMs(name: string, fallback: number): number {
  if (typeof document === 'undefined') return fallback;
  const raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const value = Number.parseFloat(raw);
  if (!Number.isFinite(value)) return fallback;
  return raw.endsWith('ms') ? value : value * 1000;
}

/**
 * First-view chart motion. The chart mounts when its frame scrolls into view (the frame keeps a
 * fixed height, so nothing shifts) and draws once. Later data changes, such as a year switch,
 * swap instantly. Reduced motion draws nothing: the final chart appears at once.
 * The chart never shows a made-up value: only the shapes grow, the numbers stay exact.
 */
export function useChartMotion() {
  const frame = useRef<HTMLDivElement | null>(null);
  const [seen, setSeen] = useState(
    () => typeof IntersectionObserver === 'undefined' || prefersReducedMotion(),
  );
  const [drawn, setDrawn] = useState(false);
  const reduced = prefersReducedMotion();

  useEffect(() => {
    const node = frame.current;
    if (seen || !node) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { threshold: 0.2 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [seen]);

  const onAnimationEnd = useCallback(() => setDrawn(true), []);

  return {
    frame,
    seen,
    /** Spread onto each Recharts series (Bar, Area, Line). */
    series: {
      isAnimationActive: !reduced && !drawn,
      animationDuration: tokenMs('--dur-draw', 700),
      animationEasing: 'ease-out' as const,
      onAnimationEnd,
    },
  };
}
