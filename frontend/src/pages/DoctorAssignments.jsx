import React, { useEffect, useState, useCallback } from 'react';
import { Bot, UserCheck } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function DoctorAssignments() {
  const { user } = useAuth();
  const { addToast } = useToast();

  const [doctors, setDoctors] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [patients, setPatients] = useState([]);
  const [suggestions, setSuggestions] = useState(null);
  const [loading, setLoading] = useState(true);

  const [assignModal, setAssignModal] = useState(false);
  const [assignForm, setAssignForm] = useState({ visit_id: '', doctor_id: '', assignment_reason: '' });

  const canAssign = [ROLES.ADMIN, ROLES.NURSE, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [dRes, aRes, pRes] = await Promise.all([
        api.get('/doctors'),
        api.get('/doctors/assignments'),
        api.get('/patients').catch(() => ({ data: [] })),
      ]);
      setDoctors(dRes.data);
      setAssignments(aRes.data);
      setPatients(pRes.data.filter((p) => p.latest_visit_id));
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load doctor assignments.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const loadAISuggestions = async () => {
    try {
      const { data } = await api.get('/doctors/suggestions');
      setSuggestions(data);
      addToast('AI Doctor Assignment Agent refreshed suggestions.', 'info');
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to fetch AI suggestions.', 'error');
    }
  };

  const handleAssignSubmit = async (e) => {
    e.preventDefault();
    try {
      await api.post('/doctors/assignments', {
        visit_id: Number(assignForm.visit_id),
        doctor_id: Number(assignForm.doctor_id),
        assignment_reason: assignForm.assignment_reason,
      });
      addToast('Doctor assigned to patient visit.', 'success');
      setAssignModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Assignment failed.', 'error');
    }
  };

  const assignmentColumns = [
    { key: 'visit_code', label: 'Visit', render: (r) => <span className="font-mono font-bold text-navy-900">{r.visit_code}</span> },
    { key: 'patient_name', label: 'Patient' },
    { key: 'doctor_name', label: 'Assigned Doctor', render: (r) => <span className="font-semibold text-navy-950">{r.doctor_name}</span> },
    { key: 'specialization', label: 'Specialty' },
    { key: 'assignment_reason', label: 'Reason' },
    { key: 'assigned_at', label: 'Assigned At', render: (r) => (r.assigned_at ? new Date(r.assigned_at).toLocaleString() : '—') },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">
            {user?.role === ROLES.DOCTOR ? 'My Patient Assignments' : 'Doctor Assignments'}
          </h1>
          <p className="text-sm text-slate-500">
            {user?.role === ROLES.DOCTOR
              ? 'Review patients and visits currently assigned to you.'
              : 'Assign specialists to patient visits, review AI match scores, and track assignment history.'}
          </p>
        </div>
        {canAssign && (
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="soft" icon={Bot} onClick={loadAISuggestions}>
              AI Assignment Suggestions
            </Button>
            <Button
              variant="primary"
              icon={UserCheck}
              onClick={() => {
                setAssignForm({
                  visit_id: patients[0]?.latest_visit_id || '',
                  doctor_id: doctors[0]?.id || '',
                  assignment_reason: '',
                });
                setAssignModal(true);
              }}
            >
              Assign Doctor to Visit
            </Button>
          </div>
        )}
      </div>

      {suggestions && (
        <div className="bg-teal-50 border border-teal-200 rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
              <Bot className="w-4 h-4 text-teal-700" /> Doctor Assignment Agent Recommendations
            </h3>
            <Button variant="ghost" size="xs" onClick={() => setSuggestions(null)}>Dismiss</Button>
          </div>
          {suggestions.recommended_doctor && (
            <p className="text-xs text-teal-900">
              <strong>Top Recommended:</strong> {suggestions.recommended_doctor.full_name} ({suggestions.recommended_doctor.specialization}) — Fit Score {suggestions.recommended_doctor.fit_score}, Active Load {suggestions.recommended_doctor.active_patients}/{suggestions.recommended_doctor.max_active_patients}
            </p>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1">
            {suggestions.candidates?.slice(0, 3).map((c) => (
              <div key={c.doctor_id} className="bg-white p-3 rounded-xl border border-teal-100 text-xs">
                <p className="font-semibold text-navy-900">{c.full_name}</p>
                <p className="text-slate-500">{c.specialization} • Score: {c.fit_score}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <DataTable columns={assignmentColumns} data={assignments} loading={loading} searchPlaceholder="Search patient, doctor, or visit..." />

      <Modal isOpen={assignModal} onClose={() => setAssignModal(false)} title="Assign Doctor to Visit" size="md">
        <form onSubmit={handleAssignSubmit} className="space-y-4">
          <SelectField
            label="Patient Visit"
            required
            value={assignForm.visit_id}
            onChange={(e) => setAssignForm({ ...assignForm, visit_id: e.target.value })}
            options={patients.map((p) => ({ value: p.latest_visit_id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <SelectField
            label="Doctor"
            required
            value={assignForm.doctor_id}
            onChange={(e) => setAssignForm({ ...assignForm, doctor_id: e.target.value })}
            options={doctors.map((d) => ({ value: d.id, label: `${d.full_name} — ${d.specialization} (${d.availability_status})` }))}
          />
          <InputField
            label="Assignment Reason"
            value={assignForm.assignment_reason}
            onChange={(e) => setAssignForm({ ...assignForm, assignment_reason: e.target.value })}
            placeholder="Primary care, specialist consult..."
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setAssignModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Assign Doctor</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
