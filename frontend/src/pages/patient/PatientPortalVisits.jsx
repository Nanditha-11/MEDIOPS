import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Stethoscope, BedDouble, CalendarClock, Activity, FlaskConical, Pill, Receipt, HeartPulse,
} from 'lucide-react';
import { usePatientPortal } from '../../hooks/usePatientPortal';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';

const fmtDate = (iso) => {
  if (!iso) return '—';
  return new Date(iso).toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export default function PatientPortalVisits() {
  const { record, loading, error } = usePatientPortal();
  const navigate = useNavigate();

  if (loading) return <p className="p-12 text-center text-sm text-slate-500">Loading admission and doctor records...</p>;
  if (error || !record) return <p className="p-8 text-center text-sm text-red-600">{error}</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Admissions & Consulted Doctors</h1>
          <p className="text-sm text-slate-500">Admission timeline, assigned bed, condition summary, and attending physicians.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" icon={FlaskConical} onClick={() => navigate('/portal/tests')}>
            Lab Tests
          </Button>
          <Button variant="outline" size="sm" icon={Pill} onClick={() => navigate('/portal/medicines')}>
            Medicines
          </Button>
          <Button variant="primary" size="sm" icon={Receipt} onClick={() => navigate('/portal/bills')}>
            Bills & Receipts
          </Button>
        </div>
      </div>

      <div className="space-y-5">
        {record.visits.map((v) => {
          const doc = v.consulted_doctors?.[0];
          return (
            <div key={v.id} className="bg-white rounded-2xl border border-slate-300/80 shadow-sm overflow-hidden">
              {/* Visit Top Header */}
              <div className="px-6 py-4 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="px-2.5 py-1 rounded-lg bg-navy-900 text-white font-mono text-xs font-bold">
                    {v.visit_code}
                  </span>
                  <div>
                    <h3 className="text-base font-bold text-navy-950 capitalize">
                      {v.department} • {v.visit_type}
                    </h3>
                    <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-0.5">
                      <CalendarClock className="w-3.5 h-3.5 text-teal-600" />
                      <span>Admitted: <strong className="text-slate-700">{fmtDate(v.admitted_at)}</strong></span>
                      {v.discharged_at && <span>• Discharged: <strong className="text-slate-700">{fmtDate(v.discharged_at)}</strong></span>}
                    </p>
                  </div>
                </div>
                <StatusBadge status={v.status} />
              </div>

              {/* 3-Column Balanced Summary Cards */}
              <div className="p-6 space-y-5">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {/* Card 1: Condition */}
                  <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                      <HeartPulse className="w-3.5 h-3.5 text-teal-600" /> Condition & Complaint
                    </p>
                    <p className="text-sm font-bold text-navy-950 leading-snug">{v.diagnosis_summary}</p>
                    <div className="text-xs text-slate-600 space-y-1 pt-1 border-t border-slate-200/70">
                      <p><strong>Complaint:</strong> {v.chief_complaint}</p>
                      <p><strong>Allergies:</strong> {v.allergies || 'None recorded'}</p>
                    </div>
                  </div>

                  {/* Card 2: Ward & Bed */}
                  <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                      <BedDouble className="w-3.5 h-3.5 text-teal-600" /> Ward & Bed
                    </p>
                    {v.bed_allocation ? (
                      <>
                        <p className="text-sm font-bold text-navy-950">
                          Bed {v.bed_allocation.bed_number}
                        </p>
                        <div className="text-xs text-slate-600 space-y-1 pt-1 border-t border-slate-200/70">
                          <p><strong>Ward:</strong> {v.bed_allocation.ward_name}</p>
                          <p><strong>Floor:</strong> {v.bed_allocation.floor} • {fmtDate(v.bed_allocation.allocated_at)}</p>
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-slate-500 pt-1">Outpatient consultation (no bed assigned).</p>
                    )}
                  </div>

                  {/* Card 3: Consulted Doctor */}
                  <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
                    <div className="flex items-center justify-between">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                        <Stethoscope className="w-3.5 h-3.5 text-teal-600" /> Consulted Doctor
                      </p>
                      {doc && <StatusBadge status={doc.status} />}
                    </div>
                    {doc ? (
                      <>
                        <p className="text-sm font-bold text-navy-950">{doc.doctor_name}</p>
                        <div className="text-xs text-slate-600 space-y-1 pt-1 border-t border-slate-200/70">
                          <p className="font-semibold text-teal-700">{doc.specialization} ({doc.qualification})</p>
                          <p>{doc.reason}</p>
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-slate-500 pt-1">Doctor assignment pending.</p>
                    )}
                  </div>
                </div>

                {/* Structured Vitals Grid */}
                {v.vitals_summary && (
                  <div className="rounded-xl border border-slate-200 bg-white p-4">
                    <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
                      <span className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                        <Activity className="w-4 h-4 text-teal-600" /> Recorded Vitals
                      </span>
                      <StatusBadge status={v.vitals_summary.priority} label={`Priority: ${v.vitals_summary.priority}`} />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center">
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-[11px] text-slate-500 block">Blood Pressure</span>
                        <strong className="text-sm text-navy-950">{v.vitals_summary.blood_pressure || '—'}</strong>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-[11px] text-slate-500 block">Heart Rate</span>
                        <strong className="text-sm text-navy-950">{v.vitals_summary.heart_rate ? `${v.vitals_summary.heart_rate} bpm` : '—'}</strong>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-[11px] text-slate-500 block">SpO2</span>
                        <strong className="text-sm text-navy-950">{v.vitals_summary.spo2 ? `${v.vitals_summary.spo2}%` : '—'}</strong>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                        <span className="text-[11px] text-slate-500 block">Temperature</span>
                        <strong className="text-sm text-navy-950">{v.vitals_summary.temperature_c ? `${v.vitals_summary.temperature_c}°C` : '—'}</strong>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
