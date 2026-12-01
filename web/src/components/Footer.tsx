import { useEffect, useState } from 'react';

export function Footer() {
  const [version, setVersion] = useState<string | null>(null);

  useEffect(() => {
    void fetch(`${import.meta.env.BASE_URL}data/meta.json`)
      .then((response) =>
        response.ok ? (response.json() as Promise<{ data_version?: string }>) : null,
      )
      .then((meta) => setVersion(meta?.data_version ?? null))
      .catch(() => setVersion(null));
  }, []);

  return (
    <footer className="site-footer">
      Fictitious company. Synthetic data. Educational only, not tax advice.
      {version ? ` Data version ${version}.` : ''}
    </footer>
  );
}
