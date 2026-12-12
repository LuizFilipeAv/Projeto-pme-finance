import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ChartFrame } from './ChartFrame';
import { prefersReducedMotion } from './motion';

function stubReducedMotion(matches: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn().mockReturnValue({ matches, addEventListener: vi.fn(), removeEventListener: vi.fn() }),
  );
}

describe('motion helpers', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('reads the reduced-motion preference', () => {
    stubReducedMotion(true);
    expect(prefersReducedMotion()).toBe(true);
    stubReducedMotion(false);
    expect(prefersReducedMotion()).toBe(false);
  });

  it('draws nothing and keeps the frame height until the chart is in view', () => {
    stubReducedMotion(false);
    const observe = vi.fn();
    class FakeObserver {
      observe = observe;
      disconnect = vi.fn();
    }
    vi.stubGlobal('IntersectionObserver', FakeObserver);
    const { container } = render(<ChartFrame height={280}>{() => <p>chart</p>}</ChartFrame>);
    expect(container.firstElementChild?.getAttribute('style')).toContain('height: 280px');
    expect(screen.queryByText('chart')).toBeNull();
    expect(observe).toHaveBeenCalled();
  });

  it('turns series animation off when reduced motion is on', () => {
    stubReducedMotion(true);
    let active: boolean | undefined;
    render(
      <ChartFrame height={100}>
        {(series) => {
          active = series.isAnimationActive;
          return <p>chart</p>;
        }}
      </ChartFrame>,
    );
    expect(active).toBe(false);
  });
});
