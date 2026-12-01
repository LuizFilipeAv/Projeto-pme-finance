import { Code2, Menu, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useEffect, useState } from 'react';

const links = [
  { to: '/', label: 'Overview', end: true },
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/evals', label: 'Evals' },
  { to: '/tools', label: 'Tools' },
];

export function TopBar() {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 0);
    update();
    window.addEventListener('scroll', update, { passive: true });
    return () => window.removeEventListener('scroll', update);
  }, []);

  return (
    <header className={`top-bar ${scrolled ? 'top-bar--scrolled' : ''}`}>
      <div className="top-bar__inner">
        <NavLink className="wordmark" to="/" onClick={() => setOpen(false)}>
          pme-finance-mcp
        </NavLink>
        <button
          className="menu-button"
          type="button"
          aria-expanded={open}
          aria-controls="site-navigation"
          onClick={() => setOpen((value) => !value)}
        >
          {open ? (
            <X aria-hidden="true" size={20} strokeWidth={1.5} />
          ) : (
            <Menu aria-hidden="true" size={20} strokeWidth={1.5} />
          )}
          <span className="sr-only">{open ? 'Close navigation' : 'Open navigation'}</span>
        </button>
        <nav
          id="site-navigation"
          className={`site-nav ${open ? 'site-nav--open' : ''}`}
          aria-label="Primary navigation"
        >
          {links.map(({ to, label, end }) => (
            <NavLink key={to} to={to} end={end} onClick={() => setOpen(false)}>
              {label}
            </NavLink>
          ))}
          <a
            className="github-link"
            href="https://github.com/LuizFilipeAv/pme-finance-mcp"
            aria-label="pme-finance-mcp on GitHub"
          >
            <Code2 aria-hidden="true" size={18} strokeWidth={1.5} />
          </a>
        </nav>
      </div>
    </header>
  );
}
