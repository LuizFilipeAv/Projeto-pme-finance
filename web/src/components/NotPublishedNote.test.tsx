import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { InstallSection } from '../pages/overview/InstallSection';
import { InstallSnippets } from '../pages/tools/InstallSnippets';

describe('not published note', () => {
  it('sits next to the uvx and docker commands on Overview and Tools, with the clone command', () => {
    for (const ui of [<InstallSection key="o" />, <InstallSnippets key="t" />]) {
      const { container, unmount } = render(ui);
      expect(screen.getByText('Not published yet.')).toBeTruthy();
      expect(container.textContent).toContain('uvx pme-finance-mcp serve --demo');
      expect(container.textContent).toContain('docker run -i ghcr.io/luizfilipeav/pme-finance-mcp');
      expect(container.textContent).toContain('uv run pme-finance-mcp serve --demo');
      expect(container.textContent).toContain('git clone https://github.com/LuizFilipeAv/');
      expect(container.querySelector('[data-temporary="remove-after-t5-1"]')).toBeTruthy();
      unmount();
    }
  });
});
