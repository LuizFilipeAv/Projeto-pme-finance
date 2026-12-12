import { useEffect, type ReactNode } from 'react';
import { HashRouter, Route, Routes, useLocation } from 'react-router-dom';
import { Footer } from './components/Footer';
import { TopBar } from './components/TopBar';
import { DashboardPage } from './pages/DashboardPage';
import { EvalsPage } from './pages/EvalsPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { OverviewPage } from './pages/OverviewPage';
import { ToolsPage } from './pages/ToolsPage';

function Title() {
  const { pathname } = useLocation();
  useEffect(() => {
    const page =
      pathname === '/'
        ? 'Overview'
        : pathname.slice(1).replace(/^./, (letter) => letter.toUpperCase()) || 'Page not found';
    document.title = `${page} · pme-finance-mcp`;
  }, [pathname]);
  return null;
}

/** Remounts on every path change so the page fades in; see .route-frame in base.css. */
function RouteFrame({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return (
    <div className="route-frame" key={pathname}>
      {children}
    </div>
  );
}

export default function App() {
  return (
    <HashRouter>
      <Title />
      <TopBar />
      <RouteFrame>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/evals" element={<EvalsPage />} />
          <Route path="/tools" element={<ToolsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </RouteFrame>
      <Footer />
    </HashRouter>
  );
}
