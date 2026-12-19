import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, UserCheck } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import { isStrongPassword, PASSWORD_POLICY_HINT } from '../utils/validators';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import PendingRegistrationsPanel from '../components/common/PendingRegistrationsPanel';
import { InputField, SelectField } from '../components/common/FormFields';

export default function Doctors() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [doctors, setDoctors] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [registrationRequests, setRegistrationRequests] = useState([]);
  const [reviewingId, setReviewingId] = useState(null);
  const [loading, setLoading] = useState(true);

  const [addDocModal, setAddDocModal] = useState(false);
  const [docForm, setDocForm] = useState({
    full_name: '',
    specialization: '',
    department_id: '',
    qualification: '',
    experience_years: 5,
    max_active_patients: 8,
    consultation_fee: 700,
    username: '',
    email: '',
    password: '',
  });

  const isAdmin = user?.role === ROLES.ADMIN;
  const canManageDoctors = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const requests = [api.get('/doctors'), api.get('/system/departments')];
      if (isAdmin) {
        requests.push(api.get('/doctors/registration-requests'));
      }
      const [dRes, depRes, reqRes] = await Promise.all(requests);
      setDoctors(dRes.data);
      setDepartments(depRes.data);
      if (reqRes) {
        setRegistrationRequests(reqRes.data);
      }
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load doctor profiles.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast, isAdmin]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleReviewRegistration = async (req, approve) => {
    setReviewingId(req.id);
    try {
      const endpoint = approve
        ? `/doctors/registration-requests/${req.id}/approve`
        : `/doctors/registration-requests/${req.id}/reject`;
      const { data } = await api.post(endpoint, {});
      addToast(
        data.message || (approve ? 'Doctor account approved and email notification sent.' : 'Doctor request declined.'),
        'success',
      );
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not process doctor registration request.', 'error');
    } finally {
      setReviewingId(null);
    }
  };

  const toggleAvailability = async (doc, status) => {
    try {
      await api.patch(`/doctors/${doc.id}/availability`, { availability_status: status });
      addToast(`${doc.full_name} marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to update availability.', 'error');
    }
  };

  const handleAddDoctor = async (e) => {
    e.preventDefault();
    if (docForm.password && !isStrongPassword(docForm.password)) {
      addToast(PASSWORD_POLICY_HINT, 'error');
      return;
    }
    try {
      const payload = {
        full_name: docForm.full_name,
        specialization: docForm.specialization,
        department_id: Number(docForm.department_id),
        qualification: docForm.qualification,
        experience_years: Number(docForm.experience_years),
        max_active_patients: Number(docForm.max_active_patients),
        consultation_fee: Number(docForm.consultation_fee),
      };
      if (docForm.username.trim()) payload.username = docForm.username.trim();
      if (docForm.email.trim()) payload.email = docForm.email.trim();
      if (docForm.password) payload.password = docForm.password;
      const { data } = await api.post('/doctors', payload);
      addToast(data.message || 'Doctor profile & login created.', 'success');
      setAddDocModal(false);
      setDocForm({
        full_name: '',
        specialization: '',
        department_id: '',
        qualification: '',
        experience_years: 5,
        max_active_patients: 8,
        consultation_fee: 700,
        username: '',
        email: '',
        password: '',
      });
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not create doctor.'), 'error');
    }
  };

  const doctorColumns = [
    { key: 'doctor_code', label: 'Code', render: (r) => <span className="font-mono font-bold text-navy-900">{r.doctor_code}</span> },
    {
      key: 'full_name',
      label: 'Doctor',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.full_name}</p>
          <p className="text-xs text-slate-500">
            {r.qualification} • {r.experience_years} yrs exp
            {r.login_username ? ` • Login: ${r.login_username}` : ''}
          </p>
        </div>
      ),
    },
    { key: 'specialization', label: 'Specialization' },
    { key: 'department_name', label: 'Department' },
    {
      key: 'load',
      label: 'Active Patients & Load',
      render: (r) => (
        <div className="space-y-1">
          <span className="font-semibold text-navy-900">
            {r.active_patient_count} / {r.max_active_patients} patients
          </span>
          {Array.isArray(r.assigned_patients) && r.assigned_patients.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {r.assigned_patients.map((pt) => (
                <span
                  key={pt.patient_id}
                  className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium bg-teal-50 text-teal-800 border border-teal-200"
                >
                  {pt.patient_name}
                </span>
              ))}
            </div>
          )}
        </div>
      ),
    },
    { key: 'availability_status', label: 'Availability', render: (r) => <StatusBadge status={r.availability_status} /> },
    {
      key: 'actions',
      label: 'Set Status',
      render: (r) =>
        canManageDoctors || user?.role === ROLES.DOCTOR ? (
          <select
            value={r.availability_status}
            onChange={(e) => toggleAvailability(r, e.target.value)}
            className="text-xs font-medium border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white text-slate-700"
          >
            <option value="available">Available</option>
            <option value="busy">Busy</option>
            <option value="off_duty">Off Duty</option>
          </select>
        ) : (
          '—'
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">
            {user?.role === ROLES.DOCTOR ? 'My Doctor Profile & Availability' : 'Doctors Directory'}
          </h1>
          <p className="text-sm text-slate-500">
            {user?.role === ROLES.DOCTOR
              ? 'View your department profile, active patient load, and update your own duty availability.'
              : 'View specialist profiles, department coverage, and live availability status.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="outline" icon={UserCheck} onClick={() => navigate('/doctor-assignments')}>
            {user?.role === ROLES.DOCTOR ? 'View My Patient Assignments' : 'Go to Doctor Assignments'}
          </Button>
          {canManageDoctors && (
            <Button
              variant="primary"
              icon={Plus}
              onClick={() => {
                setDocForm((f) => ({ ...f, department_id: departments[0]?.id || '' }));
                setAddDocModal(true);
              }}
            >
              Add Doctor
            </Button>
          )}
        </div>
      </div>

      {isAdmin && (
        <PendingRegistrationsPanel
          requests={registrationRequests}
          reviewingId={reviewingId}
          onReview={handleReviewRegistration}
        />
      )}

      <DataTable columns={doctorColumns} data={doctors} loading={loading} searchPlaceholder="Search doctors by name or specialty..." />

      {user?.role === ROLES.DOCTOR && doctors[0] && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-navy-950">
                My Assigned Patients ({doctors[0].department_name || doctors[0].specialization})
              </h2>
              <p className="text-xs text-slate-500">
                Patients assigned to {doctors[0].full_name} via registration, triage, or appointments.
              </p>
            </div>
            <Button variant="soft" size="sm" onClick={() => navigate('/patients')}>
              Open Patients List
            </Button>
          </div>
          {doctors[0].assigned_patients?.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {doctors[0].assigned_patients.map((pt) => (
                <div
                  key={`${pt.patient_id}-${pt.visit_id}`}
                  className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-sm text-navy-950">{pt.patient_name}</span>
                    <span className="font-mono text-[11px] font-bold text-teal-700 bg-teal-50 px-2 py-0.5 rounded-md border border-teal-200">
                      {pt.patient_code}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600">
                    Visit: <span className="font-mono font-semibold">{pt.visit_code}</span> • {pt.department_name}
                  </p>
                  {pt.chief_complaint && (
                    <p className="text-xs text-slate-500">Complaint: {pt.chief_complaint}</p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-500 py-2">No active patients assigned to you yet.</p>
          )}
        </div>
      )}

      <Modal isOpen={addDocModal} onClose={() => setAddDocModal(false)} title="Add Doctor Profile" size="md">
        <form onSubmit={handleAddDoctor} className="space-y-4">
          <InputField label="Full Name" required value={docForm.full_name} onChange={(e) => setDocForm({ ...docForm, full_name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Specialization" required value={docForm.specialization} onChange={(e) => setDocForm({ ...docForm, specialization: e.target.value })} />
            <SelectField
              label="Department"
              value={docForm.department_id}
              onChange={(e) => setDocForm({ ...docForm, department_id: e.target.value })}
              options={departments.map((d) => ({ value: d.id, label: d.name }))}
            />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <InputField label="Qualification" value={docForm.qualification} onChange={(e) => setDocForm({ ...docForm, qualification: e.target.value })} />
            <InputField label="Exp (Years)" type="number" value={docForm.experience_years} onChange={(e) => setDocForm({ ...docForm, experience_years: e.target.value })} />
            <InputField label="Max Patients" type="number" value={docForm.max_active_patients} onChange={(e) => setDocForm({ ...docForm, max_active_patients: e.target.value })} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-slate-100">
            <InputField
              label="Login Username (optional)"
              placeholder="Auto-generated if blank"
              value={docForm.username}
              onChange={(e) => setDocForm({ ...docForm, username: e.target.value })}
            />
            <InputField
              label="Login Email (optional)"
              type="email"
              placeholder="Auto-generated if blank"
              value={docForm.email}
              onChange={(e) => setDocForm({ ...docForm, email: e.target.value })}
            />
            <InputField
              label="Initial Password (optional: 8+ chars, numbers & special)"
              type="password"
              placeholder="Default: Password@123"
              value={docForm.password}
              onChange={(e) => setDocForm({ ...docForm, password: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setAddDocModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Create Profile</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
