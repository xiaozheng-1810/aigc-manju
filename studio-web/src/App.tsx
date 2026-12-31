import { useEffect, useState } from 'react';
import { NavLink, Route, Routes } from 'react-router-dom';
import { api } from './api';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ProjectsPage, MarketPage, StoryPage, BoardPage } from './pages/flow';
import { AssetsPage, AssetDetailPage, SamplePage, FilmPage, CostPage, TimelinePage } from './pages/media';
import { FlowPage, BudgetPage, RulesPage, KnowledgePage, EvalPage, ReconPage, AuditPage } from './pages/gov';

const NAV = [
  { sec: '创作流程', items: [
    { r: '/projects', n: '项目与选题' }, { r: '/market', n: '市场分析' }, { r: '/story', n: '故事开发' },
    { r: '/board', n: '分镜工作台' }, { r: '/assets', n: '角色与场景资产' }, { r: '/sample', n: '样片确认' },
    { r: '/film', n: '成片预览' }, { r: '/cost', n: '费用面板' }, { r: '/timeline', n: '运行时间线' }] },
  { sec: '管理', items: [
    { r: '/flow', n: '流程模板' }, { r: '/budget', n: '预算与额度' }, { r: '/rules', n: '质量规矩' },
    { r: '/knowledge', n: '行业知识' }, { r: '/eval', n: '评测中心' }, { r: '/recon', n: '对账中心' },
    { r: '/audit', n: '运行审计' }] },
];

/** 品牌 mark：与原型同源——落日渐变半穹 + 地平线双横（幻暮=暮色山门）。 */
function Mark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-label="幻暮">
      <defs>
        <linearGradient id="hm-brand" x1="16" y1="6" x2="16" y2="16" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#FFC24B" /><stop offset=".55" stopColor="#F2632E" /><stop offset="1" stopColor="#C7305E" />
        </linearGradient>
      </defs>
      <path d="M6 16a10 10 0 0 1 20 0z" fill="url(#hm-brand)" />
      <rect x="3" y="19.5" width="26" height="2.5" rx="1.25" fill="currentColor" />
      <rect x="9" y="24.5" width="14" height="2" rx="1" fill="currentColor" opacity=".45" />
    </svg>
  );
}

function SunMoon({ dark }: { dark: boolean }) {
  return dark ? (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  ) : (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  );
}

export default function App() {
  const qc = useQueryClient();
  const [locked, setLocked] = useState(false);
  const [error, setError] = useState('');
  const session = useQuery({ queryKey: ['session'], queryFn: api.session, retry: false, enabled: !locked });
  useEffect(() => {
    const reset = () => { setLocked(true); qc.clear(); };
    window.addEventListener('session-expired', reset);
    return () => window.removeEventListener('session-expired', reset);
  }, [qc]);
  if (locked || session.isError) return (
    <main className="grid min-h-screen place-items-center">
      <form className="card grid w-full max-w-sm gap-4 p-7" onSubmit={async (e) => {
        e.preventDefault();
        const key = String(new FormData(e.currentTarget).get('key') || '').trim();
        try {
          await api.login(key);
          qc.clear();
          setError('');
          setLocked(false);
          await session.refetch();
        } catch { setError('登录失败，请检查密钥和服务连接。'); }
      }}>
        <div className="brand"><Mark /><b>幻暮</b><span>登录工作台</span></div>
        <label className="grid gap-2">API 密钥
          <input className="rounded border p-2" type="password" name="key" required autoComplete="off" />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="btn primary" type="submit">进入工作台</button>
      </form>
    </main>
  );
  if (!session.data) return <main className="p-6">正在连接工作台…</main>;
  return <Studio authenticated={session.data.authenticated} />;
}

function Studio({ authenticated }: { authenticated: boolean }) {
  const [theme, setTheme] = useState(() => localStorage.getItem('hm-theme') || 'light');
  const [density, setDensity] = useState(() => localStorage.getItem('hm-density') || 'compact');
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('hm-theme', theme);
  }, [theme]);
  useEffect(() => {
    document.documentElement.dataset.density = density;
    localStorage.setItem('hm-density', density);
  }, [density]);
  const health = useQuery({
    queryKey: ['gw-health'],
    queryFn: api.gwHealth,
    refetchInterval: 15000,
  });
  const live = health.data?.ok === true;
  const dark = theme === 'dark';

  return (
    <div className="grid h-screen" style={{ gridTemplateColumns: '248px minmax(0,1fr)' }}>
      <aside className="flex flex-col overflow-hidden border-r border-slate-800 bg-slate-900">
        <div className="brand"><Mark /><b>幻暮</b><span className="mut" style={{ fontSize: 11 }}>漫剧生产线</span></div>
        <nav className="flex-1 overflow-auto px-2 pb-2.5">
          {NAV.map((g) => (
            <div key={g.sec}>
              <div className="navsec">{g.sec}</div>
              {g.items.map((i) => (
                <NavLink key={i.r} to={i.r} className={({ isActive }) => `navit${isActive ? ' on' : ''}`}>
                  {i.n}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="leftfoot">资产跨镜共享 reference · 一致性锚点</div>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="topbar">
          <span className="mono dim" style={{ fontSize: 12 }}>studio-web · 17 路由</span>
          <span className="sp" />
          {authenticated && <button className="iconbtn" onClick={async () => {
            await api.logout();
            window.dispatchEvent(new Event('session-expired'));
          }}>退出登录</button>}
          <span className={`chip ${live ? 'ok' : 'plain'}`}>{live ? 'LIVE' : 'OFFLINE'}</span>
          <span className="chip plain">{!live ? '状态未知' : health.data?.mode === 'mock' ? 'mock · 不烧积分' : 'real'}</span>
          <div className="seg">
            <button className={density === 'compact' ? 'on' : ''} onClick={() => setDensity('compact')}>紧凑</button>
            <button className={density === 'comfortable' ? 'on' : ''} onClick={() => setDensity('comfortable')}>舒适</button>
          </div>
          <button className="iconbtn" title="切换亮 / 暗主题" onClick={() => setTheme(dark ? 'light' : 'dark')}>
            <SunMoon dark={dark} />{dark ? '亮色' : '暗色'}
          </button>
        </header>
        <main className="flex-1 space-y-4 overflow-auto p-4">
          <Routes>
            <Route path="/" element={<ProjectsPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/market" element={<MarketPage />} />
            <Route path="/story" element={<StoryPage />} />
            <Route path="/board" element={<BoardPage />} />
            <Route path="/assets" element={<AssetsPage />} />
            <Route path="/assets/:anchorId" element={<AssetDetailPage />} />
            <Route path="/sample" element={<SamplePage />} />
            <Route path="/film" element={<FilmPage />} />
            <Route path="/cost" element={<CostPage />} />
            <Route path="/timeline" element={<TimelinePage />} />
            <Route path="/flow" element={<FlowPage />} />
            <Route path="/budget" element={<BudgetPage />} />
            <Route path="/rules" element={<RulesPage />} />
            <Route path="/knowledge" element={<KnowledgePage />} />
            <Route path="/eval" element={<EvalPage />} />
            <Route path="/recon" element={<ReconPage />} />
            <Route path="/audit" element={<AuditPage />} />
          </Routes>
        </main>
        <footer className="statusbar">
          <span className="mono">事件回放可恢复 · 幂等键已派生</span>
          <span className="sp" />
          <span>幻暮 · AI 漫剧自动化生产平台</span>
        </footer>
      </div>
    </div>
  );
}