import React from 'react';

export default function StatCard({ title, value, subtitle, icon: Icon, tone = 'navy', trend, onClick }) {
  const tones = {
    navy: { box: 'bg-navy-50 text-navy-900', stripe: 'border-t-navy-900' },
    teal: { box: 'bg-teal-50 text-teal-700', stripe: 'border-t-teal-600' },
    green: { box: 'bg-emerald-50 text-emerald-700', stripe: 'border-t-emerald-600' },
    amber: { box: 'bg-amber-50 text-amber-700', stripe: 'border-t-amber-500' },
    red: { box: 'bg-red-50 text-red-700', stripe: 'border-t-red-600' },
  };
  const t = tones[tone] || tones.navy;

  return (
    <div
      onClick={onClick}
      className={`bg-white rounded-2xl border border-slate-200 border-t-4 ${t.stripe} p-5 shadow-xs transition-all ${
        onClick ? 'cursor-pointer hover:shadow-md hover:border-slate-300' : ''
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{title}</p>
          <p className="mt-2 text-3xl font-bold text-navy-950 tracking-tight">{value ?? '—'}</p>
          {subtitle && <p className="mt-1.5 text-xs text-slate-500">{subtitle}</p>}
          {trend && <p className="mt-1.5 text-xs font-semibold text-teal-700">{trend}</p>}
        </div>
        {Icon && (
          <div className={`p-3 rounded-xl ${t.box}`}>
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>
    </div>
  );
}
