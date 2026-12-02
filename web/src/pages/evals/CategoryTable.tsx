import type { CSSProperties } from 'react';
import type { GroupSummary } from './types';
import {
  asNumber,
  categoriesOf,
  categoryValue,
  groupsOf,
  isBaselineMode,
  isToolsMode,
  pct,
} from './metrics';
import styles from './CategoryTable.module.css';

function columnLabel(group: GroupSummary): string {
  const model = group.model ?? 'Unknown model';
  const mode = isToolsMode(group.mode) ? 'tools' : isBaselineMode(group.mode) ? 'raw data' : '';
  return mode === '' ? model : `${model} · ${mode}`;
}

function tint(value: unknown): CSSProperties {
  const number = asNumber(value);
  if (number === null) return {};
  const strength = Math.round((Math.min(Math.abs(number - 50), 50) / 50) * 40);
  const color = number >= 50 ? 'var(--positive)' : 'var(--negative)';
  return { backgroundColor: `color-mix(in srgb, ${color} ${strength}%, transparent)` };
}

function categoryLabel(category: string): string {
  return category.replace(/_/g, ' ');
}

export function CategoryTable({ report }: { report: unknown }) {
  const groups = groupsOf(report);
  const categories = categoriesOf(groups);

  return (
    <section aria-labelledby="evals-categories">
      <h2 id="evals-categories">Accuracy by category</h2>
      {categories.length === 0 || groups.length === 0 ? (
        <p>This report does not break accuracy down by category.</p>
      ) : (
        <>
          <p>
            Numeric accuracy for each question category. The tint deepens as accuracy moves away
            from 50%; the percentage is always shown as text.
          </p>
          <div className={styles.tableWrap}>
            <table>
              <caption className="sr-only">
                Numeric accuracy by question category and eval group
              </caption>
              <thead>
                <tr>
                  <th scope="col">Category</th>
                  {groups.map((group) => (
                    <th key={columnLabel(group)} scope="col" className="numeric">
                      {columnLabel(group)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {categories.map((category) => (
                  <tr key={category}>
                    <th scope="row">{categoryLabel(category)}</th>
                    {groups.map((group) => {
                      const value = categoryValue(group, category);
                      return (
                        <td
                          key={columnLabel(group)}
                          className={`numeric tabular ${styles.heat}`}
                          style={tint(value)}
                        >
                          {pct(value)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
