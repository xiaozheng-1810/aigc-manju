import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import App from './App';
import './index.css';

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 5000 } } });

// 首帧前落主题/密度，避免亮暗闪烁（与原型默认一致：light + compact）
document.documentElement.dataset.theme = localStorage.getItem('hm-theme') || 'light';
document.documentElement.dataset.density = localStorage.getItem('hm-density') || 'compact';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);