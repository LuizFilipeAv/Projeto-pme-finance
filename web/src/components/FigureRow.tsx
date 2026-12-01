import type { ReactNode } from 'react';
export function FigureRow({ children }: { children: ReactNode }) {
  return <div className="figure-row">{children}</div>;
}
export function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <small>{label}</small>
      <strong className="tabular">{value}</strong>
    </div>
  );
}
