import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bot, Plus, Wrench, LogOut as ReleaseIcon, History, ShieldCheck } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import ConfirmDialog from '../components/common/ConfirmDialog';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function BedsWards() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [wards, setWards] = useState([]);
  const [beds, setBeds] = useState([]);
  const [patients, setPatients] = useState([]);
  const [suggestions, setSuggestions] = useState(null);
  const [loading, setLoading] = useState(true);

  const [allocModal, setAllocModal] = useState(null);
  const [allocForm, setAllocForm] = useState({ patient_id: '', notes: '' });
  const [releaseTarget, setReleaseTarget] = useState(null);
  const [addBedModal, setAddBedModal] = useState(false);
  const [bedForm, setBedForm] = useState({ bed_number: '', ward_id: '', bed_type: 'standard' });

  const canAllocate = [ROLES.ADMIN, ROLES.DOCTOR, ROLES.NURSE, ROLES.HOSPITAL_MANAGER].includes(user?.role);
  const canManageStructure = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [wRes, bRes, pRes] = await Promise.all([
        api.get('/beds/wards'),
        api.get('/beds'),
        api.get('/patients').catch(() => ({ data: [] })),
      ]);
      setWards(wRes.data);
      setBeds(bRes.data);
      setPatients(pRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load beds & wards.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAllocate = async (e) => {
    e.preventDefault();
    try {
      const selectedPatient = patients.find((p) => String(p.id) === String(allocForm.patient_id));
      await api.post('/beds/allocate', {
        bed_id: allocModal.id,
        patient_id: Number(allocForm.patient_id),
        visit_id: selectedPatient?.latest_visit_id || null,
        notes: allocForm.notes,
      });
      addToast(`Bed ${allocModal.bed_number} allocated.`, 'success');
      setAllocModal(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Bed allocation failed.', 'error');
    }
  };

  const handleRelease = async () => {
    if (!releaseTarget) return;
    try {
      await api.post(`/beds/${releaseTarget.id}/release`);
      addToast(`Bed ${releaseTarget.bed_number} released.`, 'success');
      setReleaseTarget(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Release failed.', 'error');
    }
  };

  const toggleMaintenance = async (bed) => {
    const next = bed.status === 'maintenance' ? 'available' : 'maintenance';
    try {
      await api.patch(`/beds/${bed.id}/status`, { status: next });
      addToast(`Bed ${bed.bed_number} marked ${next}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Status update failed.', 'error');
    }
  };

  const clearBedCleaning = async (bed) => {
    try {
      await api.post(`/beds/${bed.id}/clear-cleaning`);
      addToast(`Bed ${bed.bed_number} sanitization verified and ready.`, 'success');
      loadData();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const fetchSuggestions = async () => {
    try {
      const { data } = await api.get('/beds/suggestions', { params: { preferred_ward_type: 'ICU' } });
      setSuggestions(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not load AI bed suggestions.', 'error');
    }
  };

  const handleAddBed = async (e) => {
    e.preventDefault();
    try {
      await api.post('/beds', { ...bedForm, ward_id: Number(bedForm.ward_id) });
      addToast('Bed added to ward.', 'success');
      setAddBedModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not add bed.', 'error');
    }
  };

  const bedColumns = [
    { key: 'bed_number', label: 'Bed #', render: (r) => <span className="font-mono font-bold text-navy-900">{r.bed_number}</span> },
    { key: 'ward_name', label: 'Ward', render: (r) => `${r.ward_name} (${r.floor})` },
    { key: 'bed_type', label: 'Type', render: (r) => <span className="capitalize">{r.bed_type.replace('_', ' ')}</span> },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    { key: 'cleaning_status', label: 'Cleaning', render: (r) => <StatusBadge status={r.cleaning_status || 'clean'} /> },
    {
      key: 'current_patient_name',
      label: 'Occupant',
      render: (r) =>
        r.current_patient_name ? (
          <div className="space-y-0.5">
            <span className="font-medium text-navy-950 block">{r.current_patient_name}</span>
            {r.current_visit_discharge_status && (
              <StatusBadge status={r.current_visit_discharge_status} />
            )}
          </div>
        ) : (
          '—'
        ),
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          {r.status === 'available' && (r.cleaning_status || 'clean') === 'clean' && canAllocate && (
            <Button
              variant="teal"
              size="xs"
              onClick={() => {
                setAllocForm({ patient_id: patients[0]?.id || '', notes: '' });
                setAllocModal(r);
              }}
            >
              Allocate
            </Button>
          )}
          {(r.status === 'cleaning' || (r.status !== 'occupied' && r.cleaning_status === 'cleaning_required')) && canAllocate && (
            <Button variant="success" size="xs" icon={ShieldCheck} onClick={() => clearBedCleaning(r)}>
              Verify Cleaning
            </Button>
          )}
          {r.status === 'occupied' && canAllocate && (
            <Button variant="softAmber" size="xs" icon={ReleaseIcon} onClick={() => setReleaseTarget(r)}>
              Release
            </Button>
          )}
          {r.status !== 'occupied' && canAllocate && (
            <Button variant="outline" size="xs" icon={Wrench} onClick={() => toggleMaintenance(r)}>
              {r.status === 'maintenance' ? 'Restore' : 'Maintenance'}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Beds & Ward Allocation</h1>
          <p className="text-sm text-slate-500">Live ward occupancy and bed allocation controls.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="outline" icon={History} onClick={() => navigate('/bed-history')}>
            Allocation History
          </Button>
          {canAllocate && (
            <Button variant="soft" icon={Bot} onClick={fetchSuggestions}>
              AI Bed Suggestions
            </Button>
          )}
          {canManageStructure && (
            <Button
              variant="primary"
              icon={Plus}
              onClick={() => {
                setBedForm({ bed_number: '', ward_id: wards[0]?.id || '', bed_type: 'standard' });
                setAddBedModal(true);
              }}
            >
              Add Bed
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {wards.map((w) => (
          <div key={w.id} className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-teal-700">{w.ward_type}</span>
              <span className="text-xs text-slate-400">{w.floor}</span>
            </div>
            <h3 className="text-sm font-bold text-navy-950 mt-1">{w.name}</h3>
            <div className="mt-3 flex items-center justify-between text-xs pt-2.5 border-t border-slate-100">
              <span className="text-emerald-700 font-bold">{w.available_beds} Free</span>
              <span className="text-navy-800 font-bold">{w.occupied_beds} Occupied</span>
              <span className="text-amber-700 font-semibold">{w.maintenance_beds} Maint.</span>
            </div>
          </div>
        ))}
      </div>

      {suggestions && (
        <div className="bg-teal-50 border border-teal-200 rounded-2xl p-4 space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
              <Bot className="w-4 h-4 text-teal-700" /> Bed Allocation Agent Suggestions (ICU & Overflow)
            </h3>
            <Button variant="ghost" size="xs" onClick={() => setSuggestions(null)}>Dismiss</Button>
          </div>
          {suggestions.recommended_bed && (
            <p className="text-xs text-teal-900">
              <strong>Recommended Bed:</strong> {suggestions.recommended_bed.bed_number} ({suggestions.recommended_bed.ward_name}, {suggestions.recommended_bed.bed_type})
            </p>
          )}
          <p className="text-xs text-slate-600">
            Preferred available: {suggestions.preferred_available?.length || 0} • Alternative beds available: {suggestions.alternative_available?.length || 0}
          </p>
        </div>
      )}

      <DataTable columns={bedColumns} data={beds} loading={loading} searchPlaceholder="Search beds or occupants..." />

      <Modal isOpen={Boolean(allocModal)} onClose={() => setAllocModal(null)} title={`Allocate Bed ${allocModal?.bed_number || ''}`} size="sm">
        <form onSubmit={handleAllocate} className="space-y-4">
          <SelectField
            label="Patient"
            required
            value={allocForm.patient_id}
            onChange={(e) => setAllocForm({ ...allocForm, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <InputField
            label="Allocation Notes"
            value={allocForm.notes}
            onChange={(e) => setAllocForm({ ...allocForm, notes: e.target.value })}
            placeholder="Telemetry, isolation precautions..."
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setAllocModal(null)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Allocate Bed</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={addBedModal} onClose={() => setAddBedModal(false)} title="Add New Bed" size="sm">
        <form onSubmit={handleAddBed} className="space-y-4">
          <InputField label="Bed Number" required value={bedForm.bed_number} onChange={(e) => setBedForm({ ...bedForm, bed_number: e.target.value })} placeholder="e.g. ICU-05" />
          <SelectField
            label="Ward"
            value={bedForm.ward_id}
            onChange={(e) => setBedForm({ ...bedForm, ward_id: e.target.value })}
            options={wards.map((w) => ({ value: w.id, label: w.name }))}
          />
          <SelectField
            label="Bed Type"
            value={bedForm.bed_type}
            onChange={(e) => setBedForm({ ...bedForm, bed_type: e.target.value })}
            options={[
              { value: 'standard', label: 'Standard' },
              { value: 'icu_monitored', label: 'ICU Monitored' },
              { value: 'isolation', label: 'Isolation' },
            ]}
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setAddBedModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Create Bed</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(releaseTarget)}
        onClose={() => setReleaseTarget(null)}
        onConfirm={handleRelease}
        title="Release Bed"
        message={`Release bed ${releaseTarget?.bed_number} (occupied by ${releaseTarget?.current_patient_name}) back to the available pool?`}
        confirmLabel="Release Bed"
      />
    </div>
  );
}
