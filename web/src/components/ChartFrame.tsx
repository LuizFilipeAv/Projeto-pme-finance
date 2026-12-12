import type { ReactElement } from 'react';
import { ResponsiveContainer } from 'recharts';
import { useChartMotion } from '../lib/motion';

type SeriesMotion = ReturnType<typeof useChartMotion>['series'];

/**
 * Fixed-height frame for a Recharts chart. The chart mounts on first view and draws once;
 * spread `series` onto each Bar, Area and Line. The frame keeps its height, so nothing shifts.
 */
export function ChartFrame({
  height,
  children,
}: {
  height: number;
  children: (series: SeriesMotion) => ReactElement;
}) {
  const { frame, seen, series } = useChartMotion();
  return (
    <div ref={frame} style={{ height }}>
      {seen ? (
        <ResponsiveContainer width="100%" height={height}>
          {children(series)}
        </ResponsiveContainer>
      ) : null}
    </div>
  );
}
