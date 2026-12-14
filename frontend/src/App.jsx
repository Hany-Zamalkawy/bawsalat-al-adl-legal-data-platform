import { useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  BookOpenCheck,
  Clock3,
  Compass,
  GitCompareArrows,
  KeyRound,
  LayoutDashboard,
  Menu,
  Moon,
  Network,
  Scale,
  Search,
  Sun,
  X,
} from 'lucide-react';
import { apiCall, getRenderedScheme, toggleColorScheme } from './utils/api';
import OverviewPortal from './views/OverviewPortal';
import DashboardView from './views/DashboardView';
import { AssistantView, SearchView } from './views/SearchAndAssistantViews';
import { CompareView, TimelineView } from './views/CompareAndTimelineViews';
import {
  AdminGovernanceView,
  AnalyticsView,
  GraphView,
  ProceduresView,
  UpdatesView,
} from './views/GovernanceAndAnalyticsViews';

const NAV_ITEMS = [
  ['overview', 'البوابة التعريفية', Compass],
  ['dashboard', 'لوحة المعلومات', LayoutDashboard],
  ['search', 'البحث القانوني', Search],
  ['assistant', 'المساعد القانوني', Scale],
  ['compare', 'مقارنة القوانين', GitCompareArrows],
  ['timeline', 'الخط الزمني (SCD2)', Clock3],
  ['procedures', 'دليل الإجراءات', BookOpenCheck],
  ['graph', 'علاقات التشريعات', Network],
  ['updates', 'متابعة التعديلات', Bell],
  ['analytics', 'التحليلات والجودة', Activity],
  ['admin', 'المراجعة التحريرية', KeyRound],
];

export default function App() {
  const [page, setPage] = useState('dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [scheme, setScheme] = useState(() =>
    typeof window !== 'undefined' ? getRenderedScheme() : 'light'
  );

  const [health, setHealth] = useState(null);
  const [laws, setLaws] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [relations, setRelations] = useState(null);
  const [loading, setLoading] = useState(true);

  const [query, setQuery] = useState('');
  const [asOf, setAsOf] = useState('');
  const [subscriberId] = useState(() => {
    try {
      const existing = localStorage.getItem('mizan-subscriber');
      if (existing) return existing;
      const generated = crypto.randomUUID();
      localStorage.setItem('mizan-subscriber', generated);
      return generated;
    } catch {
      return '00000000-0000-4000-8000-000000000001';
    }
  });

  async function refreshPlatformData() {
    setLoading(true);
    const results = await Promise.allSettled([
      apiCall('/api/health'),
      apiCall('/api/laws?limit=300'),
      apiCall('/api/analytics'),
      apiCall('/api/graph?include_unverified=true&limit=100'),
    ]);
    if (results[0].status === 'fulfilled') setHealth(results[0].value);
    else setHealth(null);
    if (results[1].status === 'fulfilled') setLaws(results[1].value);
    if (results[2].status === 'fulfilled') setAnalytics(results[2].value);
    if (results[3].status === 'fulfilled') setRelations(results[3].value);
    setLoading(false);
  }

  useEffect(() => {
    refreshPlatformData();
    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    const onSchemeChange = () => setScheme(getRenderedScheme());
    mql.addEventListener('change', onSchemeChange);
    return () => mql.removeEventListener('change', onSchemeChange);
  }, []);

  function navigateTo(targetPage) {
    setPage(targetPage);
    setMobileMenuOpen(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handleQuickSearch(searchQuery, targetDate = '') {
    setQuery(searchQuery);
    setAsOf(targetDate);
    navigateTo('search');
  }

  const openFlags = analytics?.metrics?.failed_quality_checks;

  return (
    <div className="app-shell">
      {/* Top Institutional Bar */}
      <header className="top-bar">
        <div className="brand-group">
          <button
            type="button"
            className="icon-btn mobile-toggle"
            aria-label={mobileMenuOpen ? 'إغلاق القائمة' : 'فتح القائمة'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
          <div className="brand-mark" aria-hidden="true">
            <Scale size={20} />
          </div>
          <div className="brand-title">
            <strong>بوصلة العدل · Mizan</strong>
            <span>منصة المعلومات وهندسة البيانات القانونية المصرية</span>
          </div>
        </div>

        <div className="top-actions">
          <div className="sync-pill" title="حالة الاتصال بقاعدة البيانات PostgreSQL">
            <span className={`status-dot ${health?.status === 'ok' ? '' : 'offline'}`} />
            <span>
              {health?.status === 'ok'
                ? 'مستودع PostgreSQL متصل'
                : 'وضع المعاينة (شغّل الـ API للبيانات الحية)'}
            </span>
          </div>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setScheme(toggleColorScheme())}
            aria-label={scheme === 'dark' ? 'التبديل إلى الوضع النهاري' : 'التبديل إلى الوضع الليلي'}
          >
            {scheme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            <span>{scheme === 'dark' ? 'نهاري' : 'ليلي'}</span>
          </button>
        </div>
      </header>

      <div className="workspace-body">
        {/* Right-Side RTL Workspace Navigation Rail */}
        <aside className={`nav-rail ${mobileMenuOpen ? 'open' : ''}`}>
          <div>
            <div className="nav-section-label">مساحة العمل التشريعية</div>
            <nav aria-label="التنقل الرئيسي">
              <ul className="nav-list">
                {NAV_ITEMS.map(([id, label, Icon]) => (
                  <li key={id}>
                    <button
                      type="button"
                      className="nav-btn"
                      aria-current={page === id ? 'page' : undefined}
                      onClick={() => navigateTo(id)}
                    >
                      <span className="nav-btn-main">
                        <Icon size={17} aria-hidden="true" />
                        <span>{label}</span>
                      </span>
                      {id === 'analytics' && Number(openFlags) > 0 && (
                        <span className="nav-count">{openFlags}</span>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            </nav>
          </div>

          <div className="methodology-box">
            <strong>منهج بوصلة العدل</strong>
            <p>
              النصوص والتواريخ تُعرض مع مصادرها الرسمية وبصمة SHA-256. المعلومات الناقصة تظل معلّمة ولا
              تُقدّم كحقيقة قانونية نافذة.
            </p>
          </div>
        </aside>

        {/* Fluid Main Canvas */}
        <main className="main-canvas">
          {page === 'overview' && (
            <OverviewPortal
              analytics={analytics}
              relations={relations}
              onQuickSearch={handleQuickSearch}
              onNavigate={navigateTo}
            />
          )}
          {page === 'dashboard' && (
            <DashboardView
              analytics={analytics}
              relations={relations}
              loading={loading}
              onRefresh={refreshPlatformData}
              query={query}
              setQuery={setQuery}
              asOf={asOf}
              setAsOf={setAsOf}
              onSearch={handleQuickSearch}
              onNavigate={navigateTo}
            />
          )}
          {page === 'search' && (
            <SearchView
              key={`search-${query}-${asOf}`}
              initialQuery={query}
              initialAsOf={asOf}
              laws={laws}
            />
          )}
          {page === 'assistant' && <AssistantView />}
          {page === 'compare' && <CompareView laws={laws} />}
          {page === 'timeline' && <TimelineView laws={laws} />}
          {page === 'procedures' && <ProceduresView />}
          {page === 'graph' && <GraphView laws={laws} />}
          {page === 'updates' && <UpdatesView laws={laws} subscriberId={subscriberId} />}
          {page === 'analytics' && (
            <AnalyticsView
              initialAnalytics={analytics}
              onRefreshGlobal={refreshPlatformData}
            />
          )}
          {page === 'admin' && <AdminGovernanceView onVerified={refreshPlatformData} />}
        </main>
      </div>

      {/* Bottom Institutional Banner */}
      <footer className="bottom-banner">
        <div>
          <strong>بوصلة العدل · Mizan Legal Data Platform</strong>{' '}
          <span className="muted">
            | المعلومات مستندة إلى مصادر مسجلة؛ تحقّق من الجريدة الرسمية وتاريخ النفاذ قبل الاعتماد القضائي.
          </span>
        </div>
        <div>
          <span className="muted">تطوير وهندسة البيانات: </span>
          <strong>م. مصطفى هاني عزب (Hany-Zamalkawy)</strong>
        </div>
      </footer>
    </div>
  );
}
