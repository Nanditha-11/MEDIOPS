import React, { useEffect, useState, useCallback } from 'react';
import { Navigation, CheckCircle2, XCircle } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function AmbulanceRequests() {
  const { addToast } = useToast();
  const [data, setData] = useState({ fleet: [], requests: [] });
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [reqModal, setReqModal] = useState(false);
  const [reqForm, setReqForm] = useState({ patient_id: '', pickup_location: '', destination: 'MEDIOPS Emergency Bay', priority: 'emergency', ambulance_id: '', notes: '' });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [aRes, pRes] = await Promise.all([
        api.get('/ambulance'),
        api.get('/patients').catch(() => ({ data: [] })),
      ]);
      setData(aRes.data);
      setPatients(pRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load transport requests.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const availableFleet = data.fleet.filter((a) => a.availability_status === 'available');

  const handleRequest = async (e) => {
    e.preventDefault();
    try {
      await api.post('/ambulance/requests', {
        ...reqForm,
        patient_id: reqForm.patient_id ? Number(reqForm.patient_id) : null,
        ambulance_id: reqForm.ambulance_id ? Number(reqForm.ambulance_id) : null,
      });
      addToast('Ambulance transport request logged.', 'success');
      setReqModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Transport request failed.', 'error');
    }
  };

  const updateRequest = async (id, status) => {
    try {
      await api.patch(`/ambulance/requests/${id}`, { status });
      addToast(`Request marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const reqColumns = [
    { key: 'request_code', label: 'Request #', render: (r) => <span className="font-mono font-bold text-navy-900">{r.request_code}</span> },
    { key: 'patient_name', label: 'Patient' },
    { key: 'pickup_location', label: 'Pickup Location' },
    { key: 'destination', label: 'Destination' },
    { key: 'vehicle_number', label: 'Assigned Unit', render: (r) => r.vehicle_number || 'Unassigned' },
    { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) =>
        r.status === 'dispatched' || r.status === 'requested' ? (
          <div className="flex items-center gap-1.5">
            <Button variant="success" size="xs" icon={CheckCircle2} onClick={() => updateRequest(r.id, 'completed')}>
              Complete
            </Button>
            <Button variant="softDanger" size="xs" icon={XCircle} onClick={() => updateRequest(r.id, 'cancelled')}>
              Cancel
            </Button>
          </div>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Emergency Transport Requests</h1>
          <p className="text-sm text-slate-500">Create, dispatch, and track ambulance pickup and drop-off requests.</p>
        </div>
        <Button
          variant="teal"
          icon={Navigation}
          onClick={() => {
            setReqForm({
              patient_id: '',
              pickup_location: '',
              destination: 'MEDIOPS Emergency Bay',
              priority: 'emergency',
              ambulance_id: availableFleet[0]?.id || '',
              notes: '',
            });
            setReqModal(true);
          }}
        >
          New Transport Request
        </Button>
      </div>

      <DataTable columns={reqColumns} data={data.requests} loading={loading} searchPlaceholder="Search transport requests..." />

      <Modal isOpen={reqModal} onClose={() => setReqModal(false)} title="Create Transport Request" size="md">
        <form onSubmit={handleRequest} className="space-y-4">
          <SelectField
            label="Patient (Optional)"
            value={reqForm.patient_id}
            onChange={(e) => setReqForm({ ...reqForm, patient_id: e.target.value })}
            options={[{ value: '', label: 'External / Unregistered Emergency' }, ...patients.map((p) => ({ value: p.id, label: p.full_name }))]}
          />
          <InputField label="Pickup Location" required value={reqForm.pickup_location} onChange={(e) => setReqForm({ ...reqForm, pickup_location: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <SelectField
              label="Priority"
              value={reqForm.priority}
              onChange={(e) => setReqForm({ ...reqForm, priority: e.target.value })}
              options={[
                { value: 'emergency', label: 'Emergency' },
                { value: 'urgent', label: 'Urgent' },
                { value: 'standard', label: 'Standard' },
              ]}
            />
            <SelectField
              label="Assign Available Unit"
              value={reqForm.ambulance_id}
              onChange={(e) => setReqForm({ ...reqForm, ambulance_id: e.target.value })}
              options={[{ value: '', label: 'Queue without dispatch' }, ...availableFleet.map((a) => ({ value: a.id, label: `${a.vehicle_number} (${a.ambulance_type})` }))]}
            />
          </div>
          <InputField label="Notes" value={reqForm.notes} onChange={(e) => setReqForm({ ...reqForm, notes: e.target.value })} />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setReqModal(false)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Submit Request</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
