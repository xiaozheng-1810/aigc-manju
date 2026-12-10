import { NavLink, Route, Routes } from 'react-router-dom';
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

export default function App() {
  return (
    <div className="flex min-h-screen">
      <aside className="w-52 shrink-0 border-r border-slate-800 bg-slate-900/40 p-3">
        <div className="mb-4 px-2 text-lg font-bold tracking-widest text-slate-100">幻暮</div>
        {NAV.map((g) => (
          <div key={g.sec} className="mb-3">
            <div className="px-2 pb-1 text-[10px] uppercase tracking-wider text-slate-500">{g.sec}</div>
            {g.items.map((i) => (
              <NavLink key={i.r} to={i.r}
                className={({ isActive }) =>
                  `block rounded px-2 py-1.5 text-xs ${isActive ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:bg-slate-800/60'}`}>
                {i.n}
              </NavLink>
            ))}
          </div>
        ))}
      </aside>
      <main className="flex-1 space-y-4 p-6">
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
    </div>
  );
}