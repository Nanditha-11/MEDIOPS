import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Menu, Bell, Search, LogOut, ChevronRight, Cpu, Database, CheckCheck, ArrowRight, HelpCircle,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { canAccessRoute, ROLES } from '../../utils/roles';
import StatusBadge from '../common/StatusBadge';

export default function Navbar({
  onMenuClick,
  pageTitle,
  unreadCount = 0,
  recentNotifications = [],
  onMarkRead,
  onMarkAllRead,
}) {
  const { user, logout, systemStatus } = useAuth();
  const navigate = useNavigate();
  const [globalQuery, setGlobalQuery] = useState('');
  const [notifOpen, setNotifOpen] = useState(false);
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const handleGlobalSearch = (e) => {
    e.preventDefault();
    const q = globalQuery.trim();
    if (!q) return;
    if (/^(how|where|what|steps|guide|help|allocate|approve|bill|lab|bed|discharge)/i.test(q) || isPatient) {
      navigate(`/help-guide?q=${encodeURIComponent(q)}`);
      return;
    }
    if (canAccessRoute(user?.role, 'patients')) {
      navigate(`/patients?q=${encodeURIComponent(q)}`);
    } else {
      navigate(`/help-guide?q=${encodeURIComponent(q)}`);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/');
  };

  const isPatient = user?.role === ROLES.PATIENT;
  const aiSimulated = systemStatus?.ai_mode !== 'ollama';

  return (
    <header className="sticky top-0 z-30 h-16 bg-white border-b border-slate-200 px-4 lg:px-6 flex items-center justify-between gap-4 shadow-2xs no-print">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onMenuClick}
          className="lg:hidden p-2 rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-100"
          aria-label="Open navigation"
        >
          <Menu className="w-5 h-5" />
        </button>

        <nav className="flex items-center gap-1.5 text-sm min-w-0">
          <span className="text-slate-400 font-semibold hidden sm:inline">
            {isPatient ? 'Patient Portal' : 'MEDIOPS'}
          </span>
          <ChevronRight className="w-4 h-4 text-slate-300 hidden sm:inline" />
          <span className="font-bold text-navy-900 truncate text-base">{pageTitle}</span>
        </nav>

        <span className="hidden 2xl:inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
          Synthetic Demo Data
        </span>
      </div>

      <form onSubmit={handleGlobalSearch} className="hidden md:flex items-center flex-1 max-w-md">
        <div className="relative w-full">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={globalQuery}
            onChange={(e) => setGlobalQuery(e.target.value)}
            placeholder={isPatient ? "Ask help guide (e.g. 'how to check my bed')..." : "Search patients or ask 'how to allocate bed'..."}
            className="w-full pl-10 pr-4 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl text-slate-800 placeholder-slate-400 focus:outline-none focus:bg-white focus:ring-2 focus:ring-teal-500/30 focus:border-teal-500"
          />
        </div>
      </form>

      <div className="flex items-center gap-2.5 shrink-0">
        <button
          type="button"
          onClick={() => navigate('/help-guide')}
          className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-xl border border-slate-200 bg-white text-slate-700 hover:bg-teal-50 hover:border-teal-300 hover:text-teal-800 text-xs font-semibold transition-colors"
          title="Open Role-Based Help & Navigation Guide"
        >
          <HelpCircle className="w-4 h-4 text-teal-600" />
          <span className="hidden sm:inline">Role Guide</span>
        </button>
        {!isPatient && (
          <div className="hidden xl:flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                aiSimulated
                  ? 'bg-amber-50 text-amber-800 border-amber-200'
                  : 'bg-emerald-50 text-emerald-700 border-emerald-200'
              }`}
            >
              <Cpu className="w-3.5 h-3.5" />
              {aiSimulated ? 'AI: Simulated' : 'AI: Ollama'}
            </span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border bg-slate-50 text-slate-700 border-slate-200">
              <Database className="w-3.5 h-3.5 text-teal-600" />
              {systemStatus?.database_mode === 'postgresql' ? 'PostgreSQL' : 'SQLite Dev'}
            </span>
          </div>
        )}

        <div className="relative" ref={dropdownRef}>
          <button
              type="button"
              onClick={() => setNotifOpen((o) => !o)}
              className={`relative p-2.5 rounded-xl border transition-colors ${
                notifOpen
                  ? 'bg-teal-50 border-teal-300 text-teal-700'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50 hover:border-slate-300'
              }`}
              title="Notifications"
              aria-label="Toggle notifications"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1.5 -right-1.5 min-w-[20px] h-[20px] px-1 rounded-full bg-red-600 text-white text-[10px] font-bold flex items-center justify-center shadow-sm ring-2 ring-white">
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white rounded-2xl border border-slate-200 shadow-xl z-50 overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-navy-900">Notifications</span>
                    {unreadCount > 0 && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-red-100 text-red-700">
                        {unreadCount} unread
                      </span>
                    )}
                  </div>
                  {unreadCount > 0 && onMarkAllRead && (
                    <button
                      type="button"
                      onClick={onMarkAllRead}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-900"
                    >
                      <CheckCheck className="w-3.5 h-3.5" /> Mark all read
                    </button>
                  )}
                </div>

                <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                  {recentNotifications.length === 0 ? (
                    <p className="p-6 text-center text-xs text-slate-500">No notifications right now.</p>
                  ) : (
                    recentNotifications.slice(0, 6).map((n) => (
                      <div
                        key={n.id}
                        className={`p-3.5 text-xs space-y-1 ${n.is_read ? 'bg-white' : 'bg-teal-50/50'}`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <p className="font-semibold text-navy-950 leading-snug">{n.title}</p>
                          <StatusBadge status={n.severity || 'normal'} />
                        </div>
                        <p className="text-slate-600 leading-snug">{n.message}</p>
                        <div className="flex items-center justify-between pt-1 text-[11px] text-slate-400">
                          <span>{n.created_at ? new Date(n.created_at).toLocaleTimeString() : ''}</span>
                          {!n.is_read && onMarkRead && (
                            <button
                              type="button"
                              onClick={() => onMarkRead(n.id)}
                              className="font-semibold text-teal-700 hover:underline"
                            >
                              Mark read
                            </button>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen(false);
                    navigate(isPatient ? '/portal/notifications' : '/notifications');
                  }}
                  className="w-full px-4 py-2.5 bg-slate-50 hover:bg-slate-100 border-t border-slate-200 text-xs font-semibold text-navy-900 flex items-center justify-center gap-1.5"
                >
                  Open Notification Center <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

        <div className="flex items-center gap-2.5 pl-2.5 border-l border-slate-200">
          <div className="text-right hidden sm:block">
            <p className="text-xs font-bold text-navy-900 leading-tight">{user?.full_name}</p>
            <p className="text-[11px] text-teal-700 font-semibold">{user?.role}</p>
          </div>
          <div className="w-9 h-9 rounded-xl bg-navy-900 text-white text-xs font-bold flex items-center justify-center shadow-xs">
            {(user?.full_name || 'U').charAt(0).toUpperCase()}
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-700 hover:text-red-700 hover:bg-red-50 hover:border-red-200 transition-colors"
            title="Sign out"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden md:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  );
}
