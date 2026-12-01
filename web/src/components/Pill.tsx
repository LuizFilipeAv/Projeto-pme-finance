export function Pill({
  severity,
  children,
}: {
  severity: 'high' | 'medium' | 'low';
  children: string;
}) {
  return <span className={`pill pill--${severity}`}>{children}</span>;
}
