import React from 'react';

export default function FilterControls({ filters = [], onReset }) {
  return (
    <div className="flex flex-wrap items-center gap-2.5">
      {filters.map((f) => (
        <div key={f.key} className="flex items-center gap-1.5">
          {f.label && <span className="text-xs font-medium text-slate-500">{f.label}:</span>}
          <select
            value={f.value}
            onChange={(e) => f.onChange(e.target.value)}
            className="text-sm bg-white border border-slate-200 rounded-lg px-2.5 py-2 text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            {f.options.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      ))}
      {onReset && (
        <button
          type="button"
          onClick={onReset}
          className="text-xs font-medium text-slate-500 hover:text-navy-900 px-2.5 py-2 rounded-lg hover:bg-slate-100"
        >
          Reset
        </button>
      )}
    </div>
  );
}
