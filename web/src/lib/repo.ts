// The one place that knows where the source lives, so links never drift apart.
export const REPO_URL = 'https://github.com/LuizFilipeAv/Projeto-pme-finance';

/** Link to a file on the main branch, e.g. repoFile('docs/analytics.md'). */
export function repoFile(path: string): string {
  return `${REPO_URL}/blob/main/${path}`;
}
