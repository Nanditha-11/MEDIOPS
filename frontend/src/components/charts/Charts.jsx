import React from 'react';

export function BarChartCard({ title, subtitle, data = [], barColor = '#0f2942', accentColor = '#0d9488' }) {
  const maxVal = Math.max(1, ...data.map((d) => Number(d.value) || 0));

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-navy-950">{title}</h3>
        {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      {data.length === 0 ? (
        <p className="text-xs text-slate-400 py-8 text-center">No chart data available</p>
      ) : (
        <div className="space-y-3">
          {data.map((item, idx) => {
            const pct = Math.round(((Number(item.value) || 0) / maxVal) * 100);
            return (
              <div key={item.label || idx} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-700 truncate">{item.label}</span>
                  <span className="font-semibold text-navy-950">{item.value}</span>
                </div>
                <div className="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${Math.max(pct, item.value > 0 ? 4 : 0)}%`,
                      backgroundColor: idx % 2 === 0 ? barColor : accentColor,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function DonutChartCard({ title, subtitle, segments = [] }) {
  const total = segments.reduce((sum, s) => sum + (Number(s.value) || 0), 0);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;
  let cumulative = 0;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-navy-950">{title}</h3>
        {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      <div className="flex flex-col sm:flex-row items-center gap-6">
        <div className="relative w-32 h-32 shrink-0">
          <svg viewBox="0 0 120 120" className="w-full h-full -rotate-90">
            <circle cx="60" cy="60" r={radius} fill="none" stroke="#f1f5f9" strokeWidth="14" />
            {total > 0 &&
              segments.map((seg, i) => {
                const val = Number(seg.value) || 0;
                const dash = (val / total) * circumference;
                const offset = -(cumulative / total) * circumference;
                cumulative += val;
                return (
                  <circle
                    key={seg.label || i}
                    cx="60"
                    cy="60"
                    r={radius}
                    fill="none"
                    stroke={seg.color}
                    strokeWidth="14"
                    strokeDasharray={`${dash} ${circumference}`}
                    strokeDashoffset={offset}
                  />
                );
              })}
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-xl font-bold text-navy-950">{total}</span>
            <span className="text-[10px] uppercase tracking-wider text-slate-500">Total</span>
          </div>
        </div>
        <div className="flex-1 w-full space-y-2">
          {segments.map((seg, i) => (
            <div key={seg.label || i} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-full shrink-0" style={{ backgroundColor: seg.color }} />
                <span className="text-slate-700 font-medium">{seg.label}</span>
              </div>
              <span className="font-semibold text-navy-950">
                {seg.value} {total > 0 ? `(${Math.round(((Number(seg.value) || 0) / total) * 100)}%)` : ''}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
