import React, { useEffect, useState, useCallback } from 'react';
import { GitBranch, Bot, CheckCircle2 } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { SelectField } from '../components/common/FormFields';

export default function DepartmentRouting() {
  const { addToast } = useToast();
  const [routings, setRoutings] = useState([]);
  const [patients, setPatients] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [visitId, setVisitId] = useState('');
  const [confirmRow, setConfirmRow] = useState(null);
  const [confDept, setConfDept] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [rRes, pRes, dRes] = await Promise.all([
        api.get('/department-routing'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/system/departments'),
      ]);
      setRoutings(rRes.data);
      const visits = pRes.data.filter((p) => p.latest_visit_id);
      setPatients(visits);
      if (visits.length && !visitId) setVisitId(visits[0].latest_visit_id);
      setDepartments(dRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load department routing.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSuggest = async () => {
    if (!visitId) return;
    try {
      const { data } = await api.post('/department-routing/suggest', { visit_id: Number(visitId) });
      addToast(`Department Routing Agent recommended: ${data.recommended_department_name}`, 'info');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Routing suggestion failed.', 'error');
    }
  };

  const handleConfirm = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/department-routing/${confirmRow.id}/confirm`, {
        confirmed_department_id: Number(confDept),
      });
      addToast('Department routing confirmed.', 'success');
      setConfirmRow(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Confirmation failed.', 'error');
    }
  };

  const columns = [
    { key: 'visit_code', label: 'Visit #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.visit_code}</span> },
    { key: 'patient_name', label: 'Patient', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span> },
    { key: 'chief_complaint', label: 'Complaint' },
    { key: 'recommended_department', label: 'AI Suggested Dept', nowrap: true },
    { key: 'confirmed_department', label: 'Confirmed Dept', nowrap: true, render: (r) => r.confirmed_department || 'Pending' },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) =>
        r.status === 'suggested' ? (
          <Button
            variant="success"
            size="xs"
            icon={CheckCircle2}
            onClick={() => {
              setConfirmRow(r);
              setConfDept(r.recommended_department_id || departments[0]?.id || '');
            }}
          >
            Confirm Dept
          </Button>
        ) : (
          <span className="text-xs text-slate-400">Confirmed</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <GitBranch className="w-6 h-6 text-teal-600" /> Department Routing
          </h1>
          <p className="text-sm text-slate-500">AI-assisted department routing based on chief complaint and specialist availability.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={visitId}
            onChange={(e) => setVisitId(e.target.value)}
            className="text-sm border border-slate-300 rounded-xl px-3 py-2 bg-white"
          >
            {patients.map((p) => (
              <option key={p.latest_visit_id} value={p.latest_visit_id}>
                {p.full_name} ({p.patient_code})
              </option>
            ))}
          </select>
          <Button variant="teal" icon={Bot} onClick={handleSuggest}>
            Run Routing Agent
          </Button>
        </div>
      </div>

      <DataTable columns={columns} data={routings} loading={loading} searchPlaceholder="Search visits or departments..." />

      <Modal isOpen={Boolean(confirmRow)} onClose={() => setConfirmRow(null)} title="Confirm Department Routing" size="sm">
        <form onSubmit={handleConfirm} className="space-y-4">
          <SelectField
            label="Target Department"
            value={confDept}
            onChange={(e) => setConfDept(e.target.value)}
            options={departments.map((d) => ({ value: d.id, label: d.name }))}
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setConfirmRow(null)}>Cancel</Button>
            <Button type="submit" variant="success" size="sm">Confirm Routing</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
