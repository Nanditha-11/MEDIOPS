import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, CalendarCheck } from 'lucide-react';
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

export default function StaffShifts() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [staff, setStaff] = useState([]);
  const [hospitalTimezone, setHospitalTimezone] = useState('Asia/Kolkata');
  const [departments, setDepartments] = useState([]);
  const [registrationRequests, setRegistrationRequests] = useState([]);
  const [reviewingId, setReviewingId] = useState(null);
  const [loading, setLoading] = useState(true);

  const [staffModal, setStaffModal] = useState(false);
  const [staffForm, setStaffForm] = useState({
    full_name: '',
    designation: '',
    role_name: 'Nurse',
    department_id: '',
    phone: '',
    email: '',
    username: '',
    password: '',
  });

  const isAdmin = user?.role === ROLES.ADMIN;
  const canSchedule = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const reqs = [api.get('/staff'), api.get('/system/departments')];
      if (isAdmin) {
        reqs.push(api.get('/doctors/registration-requests'));
      }
      const [sRes, dRes, regRes] = await Promise.all(reqs);
      setStaff(sRes.data.staff || []);
      if (sRes.data.hospital_timezone) {
        setHospitalTimezone(sRes.data.hospital_timezone);
      }
      setDepartments(dRes.data);
      if (regRes) {
        setRegistrationRequests(regRes.data);
      }
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load staff directory.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast, isAdmin]);

  const handleReviewRegistration = async (req, approve) => {
    setReviewingId(req.id);
    try {
      const endpoint = approve
        ? `/doctors/registration-requests/${req.id}/approve`
        : `/doctors/registration-requests/${req.id}/reject`;
      const { data } = await api.post(endpoint, {});
      addToast(
        data.message || (approve ? 'Account approved and confirmation email sent.' : 'Registration request declined.'),
        'success',
      );
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not process registration request.', 'error');
    } finally {
      setReviewingId(null);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 30000);
    const onLive = () => loadData();
    window.addEventListener('mediops:notification', onLive);
    return () => {
      clearInterval(timer);
      window.removeEventListener('mediops:notification', onLive);
    };
  }, [loadData]);

  const handleAddStaff = async (e) => {
    e.preventDefault();
    if (staffForm.phone.trim() && !/^\d{10}$/.test(staffForm.phone.trim())) {
      addToast('Staff phone number must be exactly 10 digits.', 'error');
      return;
    }
    if (staffForm.password && !isStrongPassword(staffForm.password)) {
      addToast(PASSWORD_POLICY_HINT, 'error');
      return;
    }
    try {
      const payload = {
        full_name: staffForm.full_name,
        designation: staffForm.designation,
        role_name: staffForm.role_name,
        department_id: staffForm.department_id ? Number(staffForm.department_id) : null,
        phone: staffForm.phone || null,
        email: staffForm.email.trim() || null,
      };
      if (staffForm.username.trim()) payload.username = staffForm.username.trim();
      if (staffForm.password) payload.password = staffForm.password;
      const { data } = await api.post('/staff', payload);
      addToast(data.message || 'Staff member & login added.', 'success');
      setStaffModal(false);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Failed to add staff.'), 'error');
    }
  };

  const staffCols = [
    { key: 'staff_code', label: 'ID', render: (r) => <span className="font-mono font-bold text-navy-900">{r.staff_code}</span> },
    {
      key: 'full_name',
      label: 'Staff Name',
      render: (r) => (
        <div>
          <span className="font-semibold text-navy-950 block">{r.full_name}</span>
          {r.login_username && (
            <span className="text-[11px] text-slate-500 font-mono">
              Login: {r.login_username} ({r.login_role || 'Staff'})
            </span>
          )}
        </div>
      ),
    },
    { key: 'designation', label: 'Designation' },
    { key: 'department_name', label: 'Department' },
    { key: 'phone', label: 'Phone' },
    {
      key: 'effective_status',
      label: 'Availability',
      render: (r) => {
        const isAvailable = ['available', 'on_shift'].includes(r.effective_status);
        return (
          <StatusBadge
            status={isAvailable ? 'available' : 'unavailable'}
            label={isAvailable ? 'Available' : 'Unavailable'}
          />
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Hospital Staff Directory</h1>
          <p className="text-sm text-slate-500">
            Manage nursing, technical, and administrative staff profiles with live shift-based availability ({hospitalTimezone}).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="teal" icon={CalendarCheck} onClick={() => navigate('/shifts')}>
            Open Shift Schedule
          </Button>
          {canSchedule && (
            <Button
              variant="primary"
              icon={Plus}
              onClick={() => {
                setStaffForm({
                  full_name: '',
                  designation: '',
                  role_name: 'Nurse',
                  department_id: departments[0]?.id || '',
                  phone: '',
                  email: '',
                  username: '',
                  password: '',
                });
                setStaffModal(true);
              }}
            >
              Add Staff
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

      <DataTable columns={staffCols} data={staff} loading={loading} searchPlaceholder="Search staff by name, role, or department..." />

      <Modal isOpen={staffModal} onClose={() => setStaffModal(false)} title="Add Staff Profile & Login" size="md">
        <form onSubmit={handleAddStaff} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <InputField label="Full Name" required value={staffForm.full_name} onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })} />
            <SelectField
              label="Portal Role"
              value={staffForm.role_name}
              onChange={(e) => setStaffForm({ ...staffForm, role_name: e.target.value })}
              options={[
                { value: 'Nurse', label: 'Nurse' },
                { value: 'Receptionist', label: 'Receptionist' },
                { value: 'Pharmacist', label: 'Pharmacist' },
                { value: 'Lab Staff', label: 'Lab Staff' },
                { value: 'Hospital Manager', label: 'Hospital Manager' },
              ]}
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <InputField label="Designation" required value={staffForm.designation} onChange={(e) => setStaffForm({ ...staffForm, designation: e.target.value })} />
            <SelectField
              label="Department"
              value={staffForm.department_id}
              onChange={(e) => setStaffForm({ ...staffForm, department_id: e.target.value })}
              options={departments.map((d) => ({ value: d.id, label: d.name }))}
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <InputField
              label="Phone (10 digits)"
              maxLength={10}
              inputMode="numeric"
              placeholder="9810011009"
              value={staffForm.phone}
              onChange={(e) => setStaffForm({ ...staffForm, phone: e.target.value.replace(/\D/g, '').slice(0, 10) })}
            />
            <InputField
              label="Email (optional)"
              type="email"
              placeholder="Auto-generated if blank"
              value={staffForm.email}
              onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-slate-100">
            <InputField
              label="Login Username (optional)"
              placeholder="Auto-generated if blank"
              value={staffForm.username}
              onChange={(e) => setStaffForm({ ...staffForm, username: e.target.value })}
            />
            <InputField
              label="Initial Password (8+ chars, numbers & special)"
              type="password"
              placeholder="Default: Password@123"
              value={staffForm.password}
              onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setStaffModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Save Staff</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
