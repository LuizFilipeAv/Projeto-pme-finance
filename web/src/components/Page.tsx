import type { ReactNode } from 'react';

interface PageProps {
  title: string;
  children: ReactNode;
}

export function Page({ title, children }: PageProps) {
  return (
    <main className="page-shell">
      <div className="page-heading">
        <h1>{title}</h1>
      </div>
      {children}
    </main>
  );
}
