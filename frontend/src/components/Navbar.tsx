import React from 'react';
import { motion } from 'framer-motion';
import { LogOut, Moon, Sun } from 'lucide-react';
import { useState } from 'react';
import { getStoredTheme, toggleTheme, Theme } from '../design/theme';
import { useAuth } from '../auth/AuthContext';
import { Crest } from './Brand';

const ROLE_LABELS: Record<string, string> = {
  procurement_officer: 'Procurement',
  reviewer: 'Reviewer',
  admin: 'Administrator',
};

interface NavbarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  onOpenShortcuts?: () => void;
}

const BASE_TABS = [
  { id: 'dashboard', label: 'Overview', hint: 'Main report card: trust score and mismatches' },
  { id: 'conflicts_docs', label: 'Documents & Pipeline', hint: 'Upload GST, PAN, Bank, and ISO files' },
  { id: 'graph', label: 'Network Graph', hint: 'See links between directors and companies' },
  { id: 'chat', label: 'AI Analyst', hint: 'Ask questions and get answers with proof' },
  { id: 'compare', label: 'Tender Compare', hint: 'Compare suppliers side by side' },
  { id: 'monitoring', label: 'Watchlist & Feed', hint: 'Track expiring certificates and activity' },
  { id: 'portfolio', label: 'Portfolio Intel', hint: 'Big-picture health of all suppliers' },
];

export const Navbar: React.FC<NavbarProps> = ({ activeTab, setActiveTab, onOpenShortcuts }) => {
  const { user, logout } = useAuth();
  const TABS = user?.role === 'admin'
    ? [...BASE_TABS, { id: 'settings', label: 'Settings', hint: 'Manage users, tests, and integrations' }]
    : BASE_TABS;
  const [theme, setTheme] = useState<Theme>(() => getStoredTheme());
  const onToggleTheme = () => setTheme(toggleTheme());

  return (
    <header className="sticky top-0 z-50 glass-dark">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-col xl:flex-row items-center justify-between gap-3">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <Crest className="w-10 h-10 drop-shadow-[0_2px_6px_rgba(185,151,91,0.35)]" />
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-xl font-semibold tracking-tight text-espresso">VendorGuard</span>
              <span className="text-[10px] font-bold tracking-[0.22em] px-2 py-0.5 rounded-full border border-brass/60 text-brass-deep">AI</span>
            </div>
            <p className="hidden sm:block text-[10.5px] text-stonewarm tracking-wide font-body">
              Verify the Supplier. Verify the Evidence. Verify the AI.
            </p>
          </div>
        </div>

        {/* Tabs + session */}
        <div className="flex items-center gap-3 flex-wrap justify-center">
          <nav className="flex items-center gap-1 glass-chip p-1 rounded-xl overflow-x-auto max-w-full">
            {TABS.map(tab => {
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  title={tab.hint}
                  onClick={() => setActiveTab(tab.id)}
                  className={`relative px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap shrink-0 transition-colors duration-200 cursor-pointer ${
                    isActive
                      ? 'text-cream-50 font-semibold'
                      : 'text-stonewarm hover:text-espresso hover:bg-[var(--surface-2)]'
                  }`}
                >
                  {isActive && (
                    <motion.span
                      layoutId="nav-active-pill"
                      transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                      className="absolute inset-0 rounded-lg bg-gradient-to-b from-olive-500/90 to-olive-700/90 shadow-[inset_0_1px_0_rgba(255,255,255,0.25),0_4px_12px_-4px_rgba(60,69,37,0.7)]"
                    />
                  )}
                  <span className="relative z-10">{tab.label}</span>
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              onClick={onToggleTheme}
              title={theme === 'dark' ? 'Switch to light' : 'Switch to dark'}
              className="glass-chip px-2 py-1.5 text-stonewarm hover:text-espresso transition-colors cursor-pointer"
            >
              {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
            {onOpenShortcuts && (
              <button
                onClick={onOpenShortcuts}
                title="Keyboard Shortcuts (?)"
                className="glass-chip px-2.5 py-1.5 text-stonewarm hover:text-espresso text-xs font-mono transition-colors cursor-pointer"
              >
                ?
              </button>
            )}

            {user && (
              <div className="glass-chip flex items-center gap-2.5 pl-3 pr-1.5 py-1.5">
                <div className="text-right leading-tight">
                  <div className="text-[11.5px] font-semibold text-espresso">{user.name}</div>
                  <div className="text-[10px] text-brass-deep tracking-wide">{ROLE_LABELS[user.role] || user.role}</div>
                </div>
                <button
                  onClick={logout}
                  title="Sign out"
                  className="p-1.5 rounded-lg text-stonewarm hover:text-espresso hover:bg-terracotta/20 transition-colors duration-200 cursor-pointer"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
