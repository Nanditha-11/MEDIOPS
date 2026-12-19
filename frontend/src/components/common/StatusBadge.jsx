import React from 'react';

const VARIANT_MAP = {
  // Green
  available: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  completed: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  approved: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  paid: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  active: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  normal: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  low: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  discharged: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  confirmed: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  on_duty: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  online: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  connected: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  clean: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  present: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  cross_matched: { pill: 'bg-teal-50 text-teal-700 border-teal-200', dot: 'bg-teal-500' },
  ordered: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  verified: { pill: 'bg-teal-50 text-teal-700 border-teal-200', dot: 'bg-teal-500' },
  released: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  ready_for_discharge: { pill: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },

  // Blue / Teal
  admitted: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  scheduled: { pill: 'bg-teal-50 text-teal-700 border-teal-200', dot: 'bg-teal-500' },
  scheduled_upcoming: { pill: 'bg-teal-50 text-teal-700 border-teal-200', dot: 'bg-teal-500' },
  on_shift: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  report_uploaded: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  under_doctor_review: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  discharge_approval_pending: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  discharge_processing: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  processing: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  in_progress: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  occupied: { pill: 'bg-navy-50 text-navy-800 border-navy-200', dot: 'bg-navy-700' },
  dispatched: { pill: 'bg-sky-50 text-sky-700 border-sky-200', dot: 'bg-sky-500' },
  assigned: { pill: 'bg-teal-50 text-teal-700 border-teal-200', dot: 'bg-teal-500' },
  draft: { pill: 'bg-slate-100 text-slate-700 border-slate-300', dot: 'bg-slate-400' },

  // Amber / Orange
  awaiting_approval: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  simulated: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  pending: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  medium: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  urgent: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  maintenance: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  cleaning: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  cleaning_required: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  under_review: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  escalated: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  partial: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  partially_paid: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  low_stock: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  near_expiry: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  delayed: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  requested: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  busy: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  off_duty: { pill: 'bg-slate-100 text-slate-600 border-slate-300', dot: 'bg-slate-400' },
  on_leave: { pill: 'bg-amber-50 text-amber-800 border-amber-200', dot: 'bg-amber-500' },
  unavailable: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },

  // Red
  critical: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  emergency: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  high: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  failed: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  rejected: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  cancelled: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  unpaid: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  expired: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  absent: { pill: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  archived: { pill: 'bg-slate-100 text-slate-600 border-slate-300', dot: 'bg-slate-400' },
};

export default function StatusBadge({ status, label, className = '' }) {
  const key = String(status || '').toLowerCase().replace(/\s+/g, '_');
  const style = VARIANT_MAP[key] || { pill: 'bg-slate-100 text-slate-700 border-slate-300', dot: 'bg-slate-400' };
  const display = label || String(status || 'Unknown').replace(/_/g, ' ');

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border capitalize whitespace-nowrap ${style.pill} ${className}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${style.dot}`} />
      {display}
    </span>
  );
}
