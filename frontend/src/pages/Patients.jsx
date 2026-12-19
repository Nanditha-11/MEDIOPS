import React, { useEffect, useState, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { UserPlus, Eye, Edit3, Archive, PlusCircle, FileText, ShieldAlert } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import ConfirmDialog from '../components/common/ConfirmDialog';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

const INITIAL_FORM = {
  full_name: '',
  age: '',
  gender: 'Male',
  blood_group: 'O+',
  contact_number: '',
  email: '',
  address: '',
  emergency_contact_name: '',
  emergency_contact_phone: '',
  insurance_provider: '',
  insurance_policy_number: '',
  department_id: '',
  doctor_id: '',
  visit_type: 'outpatient',
  chief_complaint: '',
  arrival_mode: 'walk_in',
  allergies: '',
  medical_history_notes: '',
  current_medications: '',
};

export default function Patients() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [searchParams] = useSearchParams();

  const [patients, setPatients] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showArchived, setShowArchived] = useState(false);

  const [formOpen, setFormOpen] = useState(false);
  const [editingPatient, setEditingPatient] = useState(null);
  const [form, setForm] = useState(INITIAL_FORM);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const [detailPatient, setDetailPatient] = useState(null);
  const [visitModalPatient, setVisitModalPatient] = useState(null);
  const [visitForm, setVisitForm] = useState({
    department_id: '',
    doctor_id: '',
    visit_type: 'outpatient',
    chief_complaint: '',
    arrival_mode: 'walk_in',
    allergies: '',
    medical_history_notes: '',
    current_medications: '',
  });
  const [archiveTarget, setArchiveTarget] = useState(null);
  const [emergencyModal, setEmergencyModal] = useState(false);
  const [emergencyForm, setEmergencyForm] = useState({ patient_id: '1', justification: '' });
  const [emergencyResult, setEmergencyResult] = useState(null);

  const canRegister = [ROLES.ADMIN, ROLES.RECEPTIONIST, ROLES.NURSE].includes(user?.role);
  const canArchive = [ROLES.ADMIN, ROLES.RECEPTIONIST].includes(user?.role);
  const canEmergencyAccess = [ROLES.ADMIN, ROLES.DOCTOR, ROLES.NURSE].includes(user?.role);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const q = searchParams.get('q') || '';
      const [pRes, dRes, docRes] = await Promise.all([
        api.get('/patients', { params: { include_archived: showArchived, search: q || undefined } }),
        api.get('/system/departments'),
        canRegister ? api.get('/doctors').catch(() => ({ data: [] })) : Promise.resolve({ data: [] }),
      ]);
      setPatients(pRes.data);
      setDepartments(dRes.data);
      setDoctors(docRes.data || []);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load patients.', 'error');
    } finally {
      setLoading(false);
    }
  }, [showArchived, searchParams, addToast, canRegister]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const validate = () => {
    const e = {};
    if (!form.full_name.trim()) e.full_name = 'Full name is required.';
    if (!form.age || Number(form.age) < 0 || Number(form.age) > 130) e.age = 'Valid age (0-130) required.';
    if (!/^\d{10}$/.test(form.contact_number.trim())) e.contact_number = 'Contact number must be exactly 10 digits.';
    if (form.emergency_contact_phone.trim() && !/^\d{10}$/.test(form.emergency_contact_phone.trim())) {
      e.emergency_contact_phone = 'Emergency contact must be exactly 10 digits.';
    }
    if (!form.address.trim()) e.address = 'Address is required.';
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const openCreate = () => {
    setEditingPatient(null);
    setForm({ ...INITIAL_FORM, department_id: departments[0]?.id || '' });
    setErrors({});
    setFormOpen(true);
  };

  const openEdit = (p) => {
    setEditingPatient(p);
    setForm({
      ...INITIAL_FORM,
      full_name: p.full_name,
      age: String(p.age),
      gender: p.gender,
      blood_group: p.blood_group || '',
      contact_number: p.contact_number,
      email: p.email || '',
      address: p.address,
      emergency_contact_name: p.emergency_contact_name || '',
      emergency_contact_phone: p.emergency_contact_phone || '',
      insurance_provider: p.insurance_provider || '',
      insurance_policy_number: p.insurance_policy_number || '',
    });
    setErrors({});
    setFormOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    setSubmitting(true);
    try {
      const payload = {
        ...form,
        age: Number(form.age),
        department_id: form.department_id ? Number(form.department_id) : null,
        doctor_id: form.doctor_id ? Number(form.doctor_id) : null,
      };
      if (editingPatient) {
        await api.put(`/patients/${editingPatient.id}`, payload);
        addToast('Patient record updated.', 'success');
      } else {
        const { data } = await api.post('/patients', payload);
        addToast(data?.message || 'New patient registered successfully.', 'success');
      }
      setFormOpen(false);
      fetchData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Operation failed.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const viewDetail = async (id) => {
    try {
      const { data } = await api.get(`/patients/${id}`);
      setDetailPatient(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Unable to load patient history.', 'error');
    }
  };

  const handleRecordVisit = async (e) => {
    e.preventDefault();
    if (!visitForm.chief_complaint.trim() && !visitForm.department_id) return;
    try {
      const { data } = await api.post(`/patients/${visitModalPatient.id}/visits`, {
        ...visitForm,
        department_id: visitForm.department_id ? Number(visitForm.department_id) : null,
        doctor_id: visitForm.doctor_id ? Number(visitForm.doctor_id) : null,
      });
      addToast(data?.message || 'New visit & intake recorded.', 'success');
      setVisitModalPatient(null);
      fetchData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not record visit.', 'error');
    }
  };

  const handleArchiveConfirm = async () => {
    if (!archiveTarget) return;
    try {
      const { data } = await api.post(`/patients/${archiveTarget.id}/archive`);
      addToast(data.message, 'success');
      setArchiveTarget(null);
      fetchData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to update archive status.', 'error');
    }
  };

  const columns = [
    { key: 'patient_code', label: 'Patient ID', render: (r) => <span className="font-mono font-bold text-navy-900">{r.patient_code}</span> },
    {
      key: 'full_name',
      label: 'Patient Name',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.full_name}</p>
          <p className="text-xs text-slate-500">
            {r.age} yrs • {r.gender} {r.blood_group ? `• ${r.blood_group}` : ''}
          </p>
        </div>
      ),
    },
    { key: 'contact_number', label: 'Contact' },
    {
      key: 'latest_department',
      label: 'Department & Doctor',
      render: (r) => (
        <div>
          <p className="font-medium text-navy-900">{r.latest_department || 'Unassigned'}</p>
          <p className="text-xs text-slate-500">
            {r.assigned_doctor_name || (r.latest_complaint ? r.latest_complaint : 'No active doctor')}
          </p>
        </div>
      ),
    },
    { key: 'insurance_provider', label: 'Insurance', render: (r) => r.insurance_provider || 'Self-Pay' },
    {
      key: 'latest_visit_status',
      label: 'Visit & Discharge Status',
      render: (r) => (
        <div className="space-y-1">
          <StatusBadge status={r.is_archived ? 'archived' : r.latest_visit_status} />
          {!r.is_archived && r.latest_discharge_status && r.latest_discharge_status !== 'none' && r.latest_discharge_status !== r.latest_visit_status && (
            <div>
              <StatusBadge status={r.latest_discharge_status} />
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Button variant="outline" size="xs" icon={Eye} onClick={() => viewDetail(r.id)}>
            History
          </Button>
          {canRegister && (
            <>
              <Button variant="soft" size="xs" icon={Edit3} onClick={() => openEdit(r)}>
                Edit
              </Button>
              <Button
                variant="teal"
                size="xs"
                icon={PlusCircle}
                onClick={() => {
                  setVisitModalPatient(r);
                  setVisitForm({
                    department_id: departments[0]?.id || '',
                    doctor_id: '',
                    visit_type: 'outpatient',
                    chief_complaint: '',
                    arrival_mode: 'walk_in',
                    allergies: '',
                    medical_history_notes: '',
                    current_medications: '',
                  });
                }}
              >
                New Visit
              </Button>
            </>
          )}
          {canArchive && (
            <Button variant="softAmber" size="xs" icon={Archive} onClick={() => setArchiveTarget(r)}>
              {r.is_archived ? 'Restore' : 'Archive'}
            </Button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Patient Registration & Intake</h1>
          <p className="text-sm text-slate-500">
            Manage synthetic patient demographics, intake completeness, and authorized visit histories.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canEmergencyAccess && (
            <Button
              variant="softDanger"
              icon={ShieldAlert}
              onClick={() => {
                setEmergencyResult(null);
                setEmergencyForm({ patient_id: '1', justification: '' });
                setEmergencyModal(true);
              }}
            >
              Emergency Access
            </Button>
          )}
          {canRegister && (
            <Button variant="primary" icon={UserPlus} onClick={openCreate}>
              Register Patient
            </Button>
          )}
        </div>
      </div>

      <DataTable
        columns={columns}
        data={patients}
        loading={loading}
        searchPlaceholder="Search by patient name, ID, or phone..."
        filterSlot={
          <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer bg-white px-3 py-2 rounded-lg border border-slate-200">
            <input
              type="checkbox"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
              className="rounded border-slate-300 text-teal-600"
            />
            Show archived patients
          </label>
        }
      />

      <Modal
        isOpen={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingPatient ? `Edit ${editingPatient.full_name}` : 'Register New Patient & Intake'}
        subtitle="Synthetic demonstration records only. Unique Patient ID is generated automatically."
        size="xl"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <InputField
              label="Full Name"
              required
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              error={errors.full_name}
              placeholder="e.g. Anjali Verma (Demo)"
            />
            <InputField
              label="Age"
              type="number"
              required
              value={form.age}
              onChange={(e) => setForm({ ...form, age: e.target.value })}
              error={errors.age}
            />
            <SelectField
              label="Gender"
              value={form.gender}
              onChange={(e) => setForm({ ...form, gender: e.target.value })}
              options={[
                { value: 'Male', label: 'Male' },
                { value: 'Female', label: 'Female' },
                { value: 'Other', label: 'Other' },
              ]}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <InputField
              label="Contact Number (10 digits)"
              required
              maxLength={10}
              inputMode="numeric"
              value={form.contact_number}
              onChange={(e) => setForm({ ...form, contact_number: e.target.value.replace(/\D/g, '').slice(0, 10) })}
              error={errors.contact_number}
              placeholder="9820000000"
            />
            <InputField
              label="Blood Group"
              value={form.blood_group}
              onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
              placeholder="O+, A+, B-..."
            />
            <InputField
              label="Email"
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </div>

          <InputField
            label="Residential Address"
            required
            value={form.address}
            onChange={(e) => setForm({ ...form, address: e.target.value })}
            error={errors.address}
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <InputField
              label="Emergency Contact Name"
              value={form.emergency_contact_name}
              onChange={(e) => setForm({ ...form, emergency_contact_name: e.target.value })}
              placeholder="e.g. Sunita Deshmukh"
            />
            <InputField
              label="Emergency Contact Phone (10 digits)"
              maxLength={10}
              inputMode="numeric"
              value={form.emergency_contact_phone}
              onChange={(e) => setForm({ ...form, emergency_contact_phone: e.target.value.replace(/\D/g, '').slice(0, 10) })}
              error={errors.emergency_contact_phone}
              placeholder="9820010099"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <InputField
              label="Insurance Provider"
              value={form.insurance_provider}
              onChange={(e) => setForm({ ...form, insurance_provider: e.target.value })}
            />
            <InputField
              label="Policy Number"
              value={form.insurance_policy_number}
              onChange={(e) => setForm({ ...form, insurance_policy_number: e.target.value })}
            />
          </div>

          {!editingPatient && (
            <div className="pt-3 border-t border-slate-200 space-y-4">
              <p className="text-xs font-bold uppercase tracking-wider text-teal-700">
                Initial Visit &amp; Department Doctor Assignment
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <SelectField
                  label="Department"
                  value={form.department_id}
                  onChange={(e) => setForm({ ...form, department_id: e.target.value, doctor_id: '' })}
                  options={departments.map((d) => ({ value: d.id, label: d.name }))}
                />
                <SelectField
                  label="Assign Doctor"
                  value={form.doctor_id}
                  onChange={(e) => setForm({ ...form, doctor_id: e.target.value })}
                  options={[
                    { value: '', label: 'Auto-assign Dept Doctor' },
                    ...doctors
                      .filter((doc) => !form.department_id || String(doc.department_id) === String(form.department_id))
                      .map((doc) => ({
                        value: doc.id,
                        label: `${doc.full_name} (${doc.availability_status})`,
                      })),
                  ]}
                />
                <SelectField
                  label="Visit Type"
                  value={form.visit_type}
                  onChange={(e) => setForm({ ...form, visit_type: e.target.value })}
                  options={[
                    { value: 'outpatient', label: 'Outpatient' },
                    { value: 'inpatient', label: 'Inpatient' },
                    { value: 'emergency', label: 'Emergency' },
                  ]}
                />
                <SelectField
                  label="Arrival Mode"
                  value={form.arrival_mode}
                  onChange={(e) => setForm({ ...form, arrival_mode: e.target.value })}
                  options={[
                    { value: 'walk_in', label: 'Walk-in' },
                    { value: 'ambulance', label: 'Ambulance' },
                    { value: 'referral', label: 'Referral' },
                  ]}
                />
              </div>
              <InputField
                label="Chief Complaint"
                value={form.chief_complaint}
                onChange={(e) => setForm({ ...form, chief_complaint: e.target.value })}
                placeholder="Reason for visit..."
              />
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <InputField
                  label="Allergies"
                  value={form.allergies}
                  onChange={(e) => setForm({ ...form, allergies: e.target.value })}
                  placeholder="Penicillin, None..."
                />
                <InputField
                  label="Current Medications"
                  value={form.current_medications}
                  onChange={(e) => setForm({ ...form, current_medications: e.target.value })}
                />
                <InputField
                  label="Medical History Notes"
                  value={form.medical_history_notes}
                  onChange={(e) => setForm({ ...form, medical_history_notes: e.target.value })}
                />
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2.5 pt-4 border-t border-slate-200">
            <Button variant="outline" size="sm" onClick={() => setFormOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm" loading={submitting}>
              {editingPatient ? 'Update Patient' : 'Register Patient'}
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(detailPatient)}
        onClose={() => setDetailPatient(null)}
        title={detailPatient ? `${detailPatient.full_name} (${detailPatient.patient_code})` : ''}
        subtitle="Patient profile and permission-filtered visit records"
        size="lg"
      >
        {detailPatient && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs">
              <div><span className="text-slate-500 block">Age / Gender</span><strong>{detailPatient.age} / {detailPatient.gender}</strong></div>
              <div><span className="text-slate-500 block">Blood Group</span><strong>{detailPatient.blood_group || '—'}</strong></div>
              <div><span className="text-slate-500 block">Contact</span><strong>{detailPatient.contact_number}</strong></div>
              <div><span className="text-slate-500 block">Insurance</span><strong>{detailPatient.insurance_provider || 'Self-Pay'}</strong></div>
            </div>

            <div className="space-y-3">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <FileText className="w-4 h-4" /> Visit History ({detailPatient.visits?.length || 0})
              </h4>
              {detailPatient.visits?.length === 0 ? (
                <p className="text-xs text-slate-500">No visits recorded yet.</p>
              ) : (
                detailPatient.visits.map((v) => (
                  <div key={v.id} className="p-3.5 rounded-xl border border-slate-200 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-navy-950">
                        {v.visit_code} — {v.department || 'General'} ({v.visit_type})
                      </span>
                      <StatusBadge status={v.status} />
                    </div>
                    <p className="text-xs text-slate-700"><strong>Complaint:</strong> {v.chief_complaint}</p>
                    {v.intake && (
                      <p className="text-xs text-slate-600">
                        <strong>Intake:</strong> Allergies: {v.intake.allergies || 'None'} | Meds: {v.intake.current_medications || 'None'}
                      </p>
                    )}
                    {v.latest_triage && (
                      <p className="text-xs text-teal-800 bg-teal-50 px-2.5 py-1.5 rounded-lg">
                        <strong>Triage ({v.latest_triage.priority}):</strong> {v.latest_triage.vitals} — {v.latest_triage.observations}
                      </p>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(visitModalPatient)}
        onClose={() => setVisitModalPatient(null)}
        title={`Record Visit — ${visitModalPatient?.full_name || ''}`}
        size="md"
      >
        <form onSubmit={handleRecordVisit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <SelectField
              label="Department"
              value={visitForm.department_id}
              onChange={(e) => setVisitForm({ ...visitForm, department_id: e.target.value, doctor_id: '' })}
              options={departments.map((d) => ({ value: d.id, label: d.name }))}
            />
            <SelectField
              label="Assign Doctor"
              value={visitForm.doctor_id}
              onChange={(e) => setVisitForm({ ...visitForm, doctor_id: e.target.value })}
              options={[
                { value: '', label: 'Auto-assign Dept Doctor' },
                ...doctors
                  .filter((doc) => !visitForm.department_id || String(doc.department_id) === String(visitForm.department_id))
                  .map((doc) => ({
                    value: doc.id,
                    label: `${doc.full_name} (${doc.availability_status})`,
                  })),
              ]}
            />
            <SelectField
              label="Visit Type"
              value={visitForm.visit_type}
              onChange={(e) => setVisitForm({ ...visitForm, visit_type: e.target.value })}
              options={[
                { value: 'outpatient', label: 'Outpatient' },
                { value: 'inpatient', label: 'Inpatient' },
                { value: 'emergency', label: 'Emergency' },
              ]}
            />
          </div>
          <TextareaField
            label="Chief Complaint"
            required
            value={visitForm.chief_complaint}
            onChange={(e) => setVisitForm({ ...visitForm, chief_complaint: e.target.value })}
          />
          <div className="grid grid-cols-2 gap-3">
            <InputField
              label="Allergies"
              value={visitForm.allergies}
              onChange={(e) => setVisitForm({ ...visitForm, allergies: e.target.value })}
            />
            <InputField
              label="Current Medications"
              value={visitForm.current_medications}
              onChange={(e) => setVisitForm({ ...visitForm, current_medications: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" size="sm" onClick={() => setVisitModalPatient(null)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Save Visit</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(archiveTarget)}
        onClose={() => setArchiveTarget(null)}
        onConfirm={handleArchiveConfirm}
        title={archiveTarget?.is_archived ? 'Restore Patient Record' : 'Archive Patient Record'}
        message={`Are you sure you want to ${archiveTarget?.is_archived ? 'restore' : 'archive'} ${archiveTarget?.full_name}?`}
        confirmLabel={archiveTarget?.is_archived ? 'Restore' : 'Archive'}
      />

      <Modal
        isOpen={emergencyModal}
        onClose={() => setEmergencyModal(false)}
        title="Controlled Emergency Break-Glass Access"
        subtitle="Accesses an unassigned patient record during a verified clinical emergency. Audited and alerts Administration."
        size="md"
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const { data } = await api.post(`/patients/${emergencyForm.patient_id}/emergency-access`, {
                justification: emergencyForm.justification,
              });
              setEmergencyResult(data);
              addToast('Emergency access granted and logged to Audit Trail.', 'warning');
            } catch (err) {
              addToast(err.response?.data?.detail || 'Emergency access failed.', 'error');
            }
          }}
          className="space-y-4"
        >
          <InputField
            label="Patient Numeric ID"
            type="number"
            min="1"
            required
            value={emergencyForm.patient_id}
            onChange={(e) => setEmergencyForm({ ...emergencyForm, patient_id: e.target.value })}
          />
          <TextareaField
            label="Mandatory Clinical Justification (min 10 chars)"
            required
            value={emergencyForm.justification}
            onChange={(e) => setEmergencyForm({ ...emergencyForm, justification: e.target.value })}
            placeholder="e.g. Covering emergency cardiac arrest in ICU-01 while primary doctor unavailable..."
          />
          {emergencyResult && (
            <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-xs space-y-1">
              <p className="font-bold text-navy-950">{emergencyResult.full_name} ({emergencyResult.patient_code})</p>
              <p>Age {emergencyResult.age} • {emergencyResult.gender} • Blood: {emergencyResult.blood_group || '—'}</p>
              {emergencyResult.latest_visit && (
                <p>Latest Visit: {emergencyResult.latest_visit.visit_code} — {emergencyResult.latest_visit.chief_complaint}</p>
              )}
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setEmergencyModal(false)}>Close</Button>
            <Button type="submit" variant="danger" size="sm">Log & Access Record</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
