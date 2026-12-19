import React, { useState } from 'react';
import { CheckCircle2, XCircle, ShieldAlert, Clock } from 'lucide-react';
import StatusBadge from './StatusBadge';
import Button from './Button';

export default function ApprovalPanel({ approvals = [], onApprove, onReject, canApprove = true }) {
  const [notesMap, setNotesMap] = useState({});
  const [busyId, setBusyId] = useState(null);

  const handleDecision = async (id, action) => {
    setBusyId(id);
    try {
      if (action === 'approve') {
        await onApprove?.(id, notesMap[id] || '');
      } else {
        await onReject?.(id, notesMap[id] || '');
      }
    } finally {
      setBusyId(null);
    }
  };

  if (!approvals.length) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-sm text-slate-500 shadow-xs">
        No pending human approvals at this moment.
      </div>
    );
  }

  return (
    <div className="space-y-3.5">
      {approvals.map((item) => (
        <div
          key={item.id}
          className={`bg-white rounded-2xl border p-5 shadow-xs transition-colors ${
            item.status === 'pending' ? 'border-amber-300' : 'border-slate-200'
          }`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-3.5">
              <div className="p-2.5 rounded-xl bg-amber-50 text-amber-600 mt-0.5 shrink-0">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h4 className="text-sm font-bold text-navy-950">{item.title}</h4>
                  <StatusBadge status={item.status} />
                </div>
                <p className="text-xs text-slate-600 mt-1 leading-relaxed">{item.summary}</p>
                <div className="flex items-center gap-3 mt-2 text-xs text-slate-400">
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" />
                    {item.created_at ? new Date(item.created_at).toLocaleString() : 'Just now'}
                  </span>
                  {item.requested_by_name && <span>Requested by: {item.requested_by_name}</span>}
                </div>
              </div>
            </div>
          </div>

          {item.proposed_plan && (
            <div className="mt-4 p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 space-y-1.5">
              <p className="font-bold text-navy-900">Proposed Operational Plan (Human Review Required):</p>
              {typeof item.proposed_plan === 'string' ? (
                <p>{item.proposed_plan}</p>
              ) : (
                <ul className="list-disc pl-4 space-y-0.5">
                  {Object.entries(item.proposed_plan).map(([k, v]) => (
                    <li key={k}>
                      <span className="font-semibold capitalize">{k.replace(/_/g, ' ')}:</span>{' '}
                      {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {item.status === 'pending' && canApprove && (
            <div className="mt-4 flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 pt-3.5 border-t border-slate-100">
              <input
                type="text"
                value={notesMap[item.id] || ''}
                onChange={(e) => setNotesMap((prev) => ({ ...prev, [item.id]: e.target.value }))}
                placeholder="Optional reviewer note / rationale..."
                className="flex-1 px-3.5 py-2 text-xs border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              <div className="flex items-center gap-2">
                <Button
                  variant="success"
                  size="sm"
                  icon={CheckCircle2}
                  disabled={busyId === item.id}
                  onClick={() => handleDecision(item.id, 'approve')}
                >
                  Approve & Execute
                </Button>
                <Button
                  variant="softDanger"
                  size="sm"
                  icon={XCircle}
                  disabled={busyId === item.id}
                  onClick={() => handleDecision(item.id, 'reject')}
                >
                  Reject
                </Button>
              </div>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
