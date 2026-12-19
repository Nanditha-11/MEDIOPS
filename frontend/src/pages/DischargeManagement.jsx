import React, { useEffect, useState, useCallback } from 'react';
import { LogOut, Sparkles, CheckCircle2, ShieldCheck, Clock, Play } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, TextareaField } from '../components/common/FormFields';

export default function DischargeManagement() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [data, setData] = useState({ candidates: [], history: [] });
  const [loading, setLoading] = useState(true);

  const [dischargeModal, setDischargeModal] = useState(null);
  const [form, setForm] = useState({
    discharge_summary: '',
    follow_up_instructions: 'Continue prescribed medications and return for follow-up evaluation.',
    follow_up_days: 7,
    cleaning_cleared: true,
  });
  const [drafting, setDrafting] = useState(false);

  const isDoctor = user?.role === ROLES.DOCTOR;
  const canProcess = [ROLES.ADMIN, ROLES.DOCTOR, ROLES.NURSE].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/discharge/candidates');
      setData(res.data);
    } catch (err) {
      addToast(formatApiError(err, 'Failed to load discharge candidates.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleRequestApproval = async (row) => {
    try {
      const res = await api.post(`/discharge/${row.visit_id}/request-approval`);
      addToast(res.data?.message || 'Approval request sent to attending doctor.', 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not request doctor discharge approval.'), 'error');
    }
  };

  const handleDoctorApprove = async (row) => {
    try {
      const res = await api.post(`/discharge/${row.visit_id}/approve`, {
        notes: 'Clinically stable and approved for discharge.',
      });
      addToast(res.data?.message || 'Patient marked Ready for Discharge.', 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Doctor approval failed.'), 'error');
    }
  };

  const handleStartProcessing = async (row) => {
    try {
      const res = await api.post(`/discharge/${row.visit_id}/process`);
      addToast(res.data?.message || 'Moved to Discharge Processing.', 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not move to processing.'), 'error');
    }
  };

  const openDischargeModal = async (row) => {
    setDischargeModal(row);
    setDrafting(true);
    try {
      const { data: d } = await api.post(`/discharge/${row.visit_id}/draft`);
      setForm({
        discharge_summary: d.draft_summary,
        follow_up_instructions: 'Continue prescribed medications and attend follow-up review.',
        follow_up_days: d.check?.recommended_followup_days || 7,
        cleaning_cleared: true,
      });
    } catch {
      setForm((f) => ({ ...f, discharge_summary: `Discharge summary for ${row.patient_name} (${row.visit_code}).` }));
    } finally {
      setDrafting(false);
    }
  };

  const handleAuthorize = async (e) => {
    e.preventDefault();
    try {
      const { data: res } = await api.post('/discharge', {
        visit_id: dischargeModal.visit_id,
        discharge_summary: form.discharge_summary,
        follow_up_instructions: form.follow_up_instructions,
        follow_up_days: Number(form.follow_up_days),
        cleaning_cleared: form.cleaning_cleared,
      });
      addToast(`Authorized discharge finalized. Follow-up: ${res.follow_up_date}`, 'success');
      setDischargeModal(null);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Discharge completion failed.'), 'error');
    }
  };

  const columns = [
    { key: 'visit_code', label: 'Visit #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.visit_code}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'department', label: 'Department', nowrap: true },
    { key: 'active_bed_number', label: 'Bed #', nowrap: true, render: (r) => r.active_bed_number || 'Outpatient' },
    {
      key: 'discharge_status',
      label: 'Discharge Workflow Status',
      render: (r) => (
        <div className="space-y-0.5">
          <StatusBadge status={r.discharge_status} label={r.discharge_status_label} />
          {r.approved_by_doctor_name && (
            <p className="text-[11px] text-emerald-700 font-medium">
              Approved by {r.approved_by_doctor_name}
            </p>
          )}
        </div>
      ),
    },
    {
      key: 'ready_for_discharge',
      label: 'Clinical Readiness',
      render: (r) =>
        r.ready_for_discharge ? (
          <StatusBadge status="available" label="Doctor Approved" />
        ) : (
          <span className="text-xs font-semibold text-amber-700">{r.blockers.join(' ')}</span>
        ),
    },
    {
      key: 'actions',
      label: 'Action',
      render: (r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          {isDoctor && !r.doctor_approved && (
            <Button variant="success" size="xs" icon={ShieldCheck} onClick={() => handleDoctorApprove(r)}>
              Approve Discharge
            </Button>
          )}
          {!isDoctor && !r.doctor_approved && r.discharge_status === 'admitted' && canProcess && (
            <Button variant="softAmber" size="xs" icon={Clock} onClick={() => handleRequestApproval(r)}>
              Request Doctor Approval
            </Button>
          )}
          {r.doctor_approved && r.discharge_status === 'ready_for_discharge' && canProcess && (
            <Button variant="soft" size="xs" icon={Play} onClick={() => handleStartProcessing(r)}>
              Process
            </Button>
          )}
          {(isDoctor || (canProcess && r.doctor_approved)) ? (
            <Button variant="primary" size="xs" icon={Sparkles} onClick={() => openDischargeModal(r)}>
              {isDoctor && !r.doctor_approved ? 'Approve & Discharge' : 'Finalize Discharge'}
            </Button>
          ) : !r.doctor_approved ? (
            <span className="text-[11px] font-semibold text-slate-500">Doctor approval required</span>
          ) : null}
        </div>
      ),
    },
  ];

  const historyCols = [
    { key: 'visit_code', label: 'Visit #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.visit_code}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true },
    { key: 'approved_by_doctor', label: 'Approving Doctor', render: (r) => r.approved_by_doctor || '—' },
    { key: 'discharge_status', label: 'Status', render: (r) => <StatusBadge status={r.discharge_status || 'discharged'} /> },
    { key: 'discharged_at', label: 'Discharged At', render: (r) => (r.discharged_at ? new Date(r.discharged_at).toLocaleString() : '—') },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <LogOut className="w-6 h-6 text-teal-600" /> Discharge Management
        </h1>
        <p className="text-sm text-slate-500">
          Clinical discharge requires attending Doctor approval before staff processing, official completion, and bed release.
        </p>
      </div>

      <DataTable columns={columns} data={data.candidates} loading={loading} searchPlaceholder="Search patient or visit..." />

      {data.history?.length > 0 && (
        <div className="space-y-3 pt-2">
          <h2 className="text-base font-bold text-navy-950">Completed Discharges Audit History</h2>
          <DataTable columns={historyCols} data={data.history} loading={false} searchPlaceholder="Search discharge history..." />
        </div>
      )}

      <Modal isOpen={Boolean(dischargeModal)} onClose={() => setDischargeModal(null)} title={`Finalize Discharge — ${dischargeModal?.patient_name || ''}`} size="lg">
        <form onSubmit={handleAuthorize} className="space-y-4">
          {drafting && <p className="text-xs text-teal-700 font-semibold">Generating verified AI discharge summary draft...</p>}
          <TextareaField
            label="Discharge Summary (Review & Edit Before Completion)"
            rows={7}
            required
            value={form.discharge_summary}
            onChange={(e) => setForm({ ...form, discharge_summary: e.target.value })}
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <InputField
              label="Follow-up Instructions"
              value={form.follow_up_instructions}
              onChange={(e) => setForm({ ...form, follow_up_instructions: e.target.value })}
            />
            <InputField
              label="Schedule Follow-up After (Days)"
              type="number"
              min="1"
              max="90"
              value={form.follow_up_days}
              onChange={(e) => setForm({ ...form, follow_up_days: e.target.value })}
            />
          </div>
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={form.cleaning_cleared}
              onChange={(e) => setForm({ ...form, cleaning_cleared: e.target.checked })}
              className="rounded border-slate-300 text-teal-600"
            />
            Bed cleaning &amp; sanitation cleared (release bed to available pool only upon discharge completion)
          </label>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setDischargeModal(null)}>Cancel</Button>
            <Button type="submit" variant="success" size="sm" icon={CheckCircle2}>Complete Discharge &amp; Release Bed</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
