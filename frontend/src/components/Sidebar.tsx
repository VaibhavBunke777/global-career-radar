import React from 'react';
import {
  Activity,
  BarChart3,
  Bell,
  Bookmark,
  Briefcase,
  Building2,
  Compass,
  Cpu,
  FileText,
  Globe2,
  GraduationCap,
  Kanban,
  Landmark,
  Layers,
  LayoutDashboard,
  LineChart,
  LogOut,
  MapPin,
  Radar,
  Settings,
  Sparkles,
  Wallet,
  Wand2,
  X,
} from 'lucide-react';
import { NavSection } from '../types';

interface Props {
  active: NavSection;
  onSelect: (sec: NavSection) => void;
  unreadCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onLogout: () => void;
  authRequired?: boolean;
}

const NAV_ITEMS: { id: NavSection; label: string; icon: React.ComponentType<{ className?: string }>; group: string }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, group: 'CORE' },
  { id: 'india', label: 'India Jobs', icon: MapPin, group: 'CORE' },
  { id: 'dubai_finance', label: 'Dubai Finance Hub', icon: Compass, group: 'CORE' },
  { id: 'feed', label: 'Live Job Feed', icon: Activity, group: 'CORE' },
  { id: 'finance', label: 'Finance', icon: Landmark, group: 'VERTICALS' },
  { id: 'consulting', label: 'Consulting', icon: Briefcase, group: 'VERTICALS' },
  { id: 'quant', label: 'Quant & Trading', icon: LineChart, group: 'VERTICALS' },
  { id: 'product', label: 'Product & Technology', icon: Layers, group: 'VERTICALS' },
  { id: 'fintech', label: 'Fintech', icon: Wallet, group: 'VERTICALS' },
  { id: 'ai_business', label: 'AI & Business', icon: Cpu, group: 'VERTICALS' },
  { id: 'graduate', label: 'Graduate Programs', icon: GraduationCap, group: 'VERTICALS' },
  { id: 'international', label: 'International', icon: Globe2, group: 'GLOBAL' },
  { id: 'foreign_remote_ai', label: 'Foreign Remote & AI', icon: Sparkles, group: 'GLOBAL' },
  { id: 'resumes', label: 'My Resumes', icon: FileText, group: 'WORKFLOW' },
  { id: 'ats_studio', label: 'ATS Resume Studio', icon: Wand2, group: 'WORKFLOW' },
  { id: 'saved', label: 'Saved Jobs', icon: Bookmark, group: 'WORKFLOW' },
  { id: 'tracker', label: 'Application Tracker', icon: Kanban, group: 'WORKFLOW' },
  { id: 'companies', label: 'Company Watchlist', icon: Building2, group: 'INTELLIGENCE' },
  { id: 'notifications', label: 'Notification Centre', icon: Bell, group: 'INTELLIGENCE' },
  { id: 'analytics', label: 'Analytics', icon: BarChart3, group: 'INTELLIGENCE' },
  { id: 'settings', label: 'Settings', icon: Settings, group: 'SYSTEM' },
];

export const Sidebar: React.FC<Props> = ({
  active,
  onSelect,
  unreadCount,
  mobileOpen,
  onCloseMobile,
  onLogout,
  authRequired = false,
}) => {
  const groups = ['CORE', 'VERTICALS', 'GLOBAL', 'WORKFLOW', 'INTELLIGENCE', 'SYSTEM'];

  const body = (
    <div className="flex flex-col h-full bg-[#0C0F16] border-r border-[#1E2534] w-64 select-none">
      <div className="px-4 py-4 border-b border-[#1E2534] flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
            <Radar className="w-4 h-4" />
          </div>
          <div>
            <div className="text-xs font-bold tracking-wider text-white uppercase">Career Radar</div>
            <div className="flex items-center gap-1.5 text-[10px] font-mono text-emerald-400">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
              IITB &apos;27 LIVE
            </div>
          </div>
        </div>
        <button onClick={onCloseMobile} className="lg:hidden text-slate-400 hover:text-white p-1">
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto py-3 px-2.5 space-y-4">
        {groups.map((grp) => (
          <div key={grp}>
            <div className="px-2.5 mb-1 text-[10px] font-mono font-semibold tracking-widest text-slate-500">
              {grp}
            </div>
            <div className="space-y-0.5">
              {NAV_ITEMS.filter((n) => n.group === grp).map((item) => {
                const Icon = item.icon;
                const isActive = active === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      onSelect(item.id);
                      onCloseMobile();
                    }}
                    className={`w-full flex items-center justify-between px-2.5 py-2 rounded-md text-xs font-medium transition ${
                      isActive
                        ? 'bg-blue-600/15 text-blue-300 border border-blue-500/30'
                        : 'text-slate-400 hover:text-slate-100 hover:bg-[#161B26] border border-transparent'
                    }`}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-blue-400' : 'text-slate-500'}`} />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.id === 'dubai_finance' && (
                      <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono font-bold rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                        UAE
                      </span>
                    )}
                    {item.id === 'ats_studio' && (
                      <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono font-bold rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                        95+
                      </span>
                    )}
                    {item.id === 'notifications' && unreadCount > 0 && (
                      <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/40">
                        {unreadCount > 99 ? '99+' : unreadCount}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      <div className="p-3 border-t border-[#1E2534] flex items-center justify-between">
        <div className="truncate">
          <div className="text-xs font-medium text-slate-200 truncate">Vaibhav Bunke</div>
          <div className="text-[11px] font-mono text-slate-500 truncate">B.Tech Env &apos;27 • CFA L1</div>
        </div>
        {authRequired && (
          <button
            onClick={onLogout}
            title="Sign out"
            className="p-1.5 text-slate-400 hover:text-rose-400 rounded hover:bg-[#161B26] transition"
          >
            <LogOut className="w-4 h-4" />
          </button>
        )}
      </div>
    </div>
  );

  return (
    <>
      <div className="hidden lg:block shrink-0">{body}</div>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/70" onClick={onCloseMobile} />
          <div className="relative z-10">{body}</div>
        </div>
      )}
    </>
  );
};
