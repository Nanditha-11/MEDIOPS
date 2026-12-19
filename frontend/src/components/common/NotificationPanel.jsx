import React from 'react';
import { Bell, CheckCheck, AlertCircle, AlertTriangle, Info } from 'lucide-react';
import StatusBadge from './StatusBadge';
import Button from './Button';

const SEVERITY_META = {
  critical: {
    stripe: 'border-l-4 border-l-red-600',
    iconBg: 'bg-red-50 text-red-600',
    Icon: AlertCircle,
  },
  warning: {
    stripe: 'border-l-4 border-l-amber-500',
    iconBg: 'bg-amber-50 text-amber-600',
    Icon: AlertTriangle,
  },
  normal: {
    stripe: 'border-l-4 border-l-teal-600',
    iconBg: 'bg-teal-50 text-teal-600',
    Icon: Info,
  },
};

export default function NotificationPanel({ notifications = [], onMarkRead }) {
  if (!notifications.length) {
    return (
      <div className="p-12 text-center">
        <div className="w-12 h-12 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center mx-auto mb-3">
          <Bell className="w-6 h-6" />
        </div>
        <p className="text-sm font-semibold text-slate-700">You are all caught up</p>
        <p className="text-xs text-slate-500 mt-1">No notifications match the selected filter.</p>
      </div>
    );
  }

  return (
    <div className="divide-y divide-slate-200">
      {notifications.map((n) => {
        const sev = SEVERITY_META[n.severity] || SEVERITY_META.normal;
        const SevIcon = sev.Icon;
        return (
          <div
            key={n.id}
            className={`p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors ${
              sev.stripe
            } ${n.is_read ? 'bg-white' : 'bg-sky-50/40'}`}
          >
            <div className="flex items-start gap-3.5 min-w-0">
              <div className={`p-2 rounded-xl shrink-0 mt-0.5 ${sev.iconBg}`}>
                <SevIcon className="w-5 h-5" />
              </div>
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  {!n.is_read && (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-teal-600 text-white">
                      Unread
                    </span>
                  )}
                  <p className="text-sm font-bold text-navy-950">{n.title}</p>
                  <StatusBadge status={n.severity || 'normal'} />
                  {n.category && (
                    <span className="text-[11px] font-medium px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 capitalize">
                      {n.category.replace('_', ' ')}
                    </span>
                  )}
                </div>
                <p className="text-sm text-slate-600 leading-relaxed">{n.message}</p>
                <p className="text-xs text-slate-400">
                  {n.created_at ? new Date(n.created_at).toLocaleString() : 'Just now'}
                  {n.target_role ? ` • Audience: ${n.target_role}` : ''}
                </p>
              </div>
            </div>

            {!n.is_read && onMarkRead ? (
              <Button
                variant="soft"
                size="sm"
                icon={CheckCheck}
                onClick={() => onMarkRead(n.id)}
                className="shrink-0 self-start sm:self-center"
              >
                Mark as Read
              </Button>
            ) : (
              <span className="text-xs font-medium text-slate-400 shrink-0 self-start sm:self-center px-2">
                Read
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
