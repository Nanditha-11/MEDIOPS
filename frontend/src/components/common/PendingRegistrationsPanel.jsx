import React from 'react';
import { CheckCircle2, Mail, XCircle } from 'lucide-react';
import Button from './Button';

export default function PendingRegistrationsPanel({
  requests = [],
  reviewingId = null,
  onReview,
}) {
  const pending = requests.filter((r) => r.status === 'pending');
  if (pending.length === 0) return null;

  return (
    <div className="bg-white rounded-2xl border border-amber-200 shadow-xs overflow-hidden">
      <div className="px-5 py-3.5 bg-amber-50 border-b border-amber-200 flex items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-bold text-amber-950">
            Pending Staff &amp; Doctor Registration Requests ({pending.length})
          </h2>
          <p className="text-xs text-amber-800">
            Self-registered Doctors, Nurses, Receptionists, Pharmacists, Lab Staff, and Managers cannot sign in until Admin approves and notifies their email.
          </p>
        </div>
      </div>
      <div className="divide-y divide-slate-100">
        {pending.map((req) => (
          <div key={req.id} className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-sm text-navy-950">{req.full_name}</span>
                <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-teal-50 text-teal-800 border border-teal-200">
                  {req.requested_role || 'Doctor'}
                </span>
                {req.specialization && (
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 text-[#0B3A63] border border-sky-200">
                    {req.specialization}
                  </span>
                )}
                <span className="text-xs text-slate-500">{req.department_name}</span>
              </div>
              <p className="text-xs text-slate-600 flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="inline-flex items-center gap-1">
                  <Mail className="w-3.5 h-3.5 text-slate-400" /> {req.email}
                </span>
                <span className="font-mono text-slate-500">@{req.username}</span>
                {req.qualification && <span>{req.qualification}</span>}
                <span>{req.experience_years} yrs exp</span>
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <Button
                variant="teal"
                size="sm"
                icon={CheckCircle2}
                loading={reviewingId === req.id}
                onClick={() => onReview(req, true)}
              >
                Approve &amp; Send Email
              </Button>
              <Button
                variant="outline"
                size="sm"
                icon={XCircle}
                loading={reviewingId === req.id}
                onClick={() => onReview(req, false)}
              >
                Reject
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
