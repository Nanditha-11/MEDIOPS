import React, { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import {
  ArrowLeft, UserPlus, AlertCircle, ShieldCheck, Eye, EyeOff,
  Stethoscope, UserRound, CheckCircle2,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { getHomeRouteForRole } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import { getPasswordValidationError } from '../utils/validators';
import PublicNavbar from '../components/layout/PublicNavbar';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';
import hospitalHeroImg from '../assets/mediops-hospital.jpg';

const EMAIL_RE = /^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$/i;

export default function Register() {
  const { user, registerPatient } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [accountType, setAccountType] = useState('patient'); // patient | staff
  const [departments, setDepartments] = useState([]);
  const [staffSubmitted, setStaffSubmitted] = useState(null);

  const [form, setForm] = useState({
    requested_role: 'Doctor',
    full_name: '',
    username: '',
    email: '',
    password: '',
    confirm_password: '',
    age: '',
    gender: 'Male',
    blood_group: 'O+',
    contact_number: '',
    address: '',
    specialization: '',
    department_id: '',
    qualification: '',
    experience_years: '5',
  });
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState('');
  const [passwordWarning, setPasswordWarning] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api
      .get('/auth/departments')
      .then(({ data }) => {
        if (Array.isArray(data) && data.length > 0) {
          setDepartments(data);
          setForm((prev) => (prev.department_id ? prev : { ...prev, department_id: String(data[0].id) }));
        }
      })
      .catch(() => {});
  }, []);

  if (user) {
    return <Navigate to={getHomeRouteForRole(user.role)} replace />;
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setPasswordWarning('');

    const cleanEmail = form.email.trim().toLowerCase();
    if (!EMAIL_RE.test(cleanEmail) || cleanEmail.includes('..')) {
      setError('Please enter a valid email address (e.g. name@example.com).');
      return;
    }
    const pwErr = getPasswordValidationError(form.password);
    if (pwErr) {
      setPasswordWarning(pwErr);
      return;
    }
    if (form.password !== form.confirm_password) {
      setError('Password and Re-enter Password do not match.');
      return;
    }
    if (!/^\d{10}$/.test(form.contact_number)) {
      setError('Contact number must be exactly 10 digits.');
      return;
    }

    setSubmitting(true);
    try {
      if (accountType === 'staff') {
        if (form.requested_role === 'Doctor' && !form.specialization.trim()) {
          setError('Please enter your medical specialization.');
          setSubmitting(false);
          return;
        }
        const { data } = await api.post('/auth/register-staff', {
          requested_role: form.requested_role,
          full_name: form.full_name.trim(),
          username: form.username.trim(),
          email: cleanEmail,
          password: form.password,
          confirm_password: form.confirm_password,
          specialization: form.specialization.trim() || null,
          department_id: form.department_id ? Number(form.department_id) : null,
          qualification: form.qualification.trim() || null,
          experience_years: Number(form.experience_years || 1),
          contact_number: form.contact_number,
        });
        setStaffSubmitted({
          requested_role: form.requested_role,
          email: cleanEmail,
          full_name: form.full_name.trim(),
          specialization: form.specialization.trim() || form.requested_role,
          message: data.message,
        });
        addToast(`${form.requested_role} registration sent to Hospital Admin for approval.`, 'success');
      } else {
        await registerPatient({
          full_name: form.full_name.trim(),
          username: form.username.trim(),
          email: cleanEmail,
          password: form.password,
          confirm_password: form.confirm_password,
          age: Number(form.age),
          gender: form.gender,
          blood_group: form.blood_group,
          contact_number: form.contact_number,
          address: form.address.trim(),
        });
        addToast('Patient portal account registered successfully!', 'success');
        navigate('/portal', { replace: true });
      }
    } catch (err) {
      setError(formatApiError(err, 'Registration failed. Please check your details.'));
    } finally {
      setSubmitting(false);
    }
  };

  const isStaff = accountType === 'staff';

  return (
    <div
      className="min-h-screen bg-cover bg-center bg-fixed flex flex-col"
      style={{ backgroundImage: `url(${hospitalHeroImg})` }}
    >
      <div className="flex flex-col min-h-screen">
        <PublicNavbar />

        <main className="flex-1 flex flex-col items-center justify-center px-4 py-10">
          <div className="w-full max-w-2xl space-y-4">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 shadow-sm text-xs font-semibold text-slate-700 hover:text-[#0B3A63]"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back to MEDIOPS Home
            </Link>

            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden">
              <div
                className={`px-7 py-5 border-b flex items-center gap-3.5 ${
                  isStaff ? 'bg-[#0B3A63] border-[#092f50] text-white' : 'bg-teal-600 border-teal-700 text-white'
                }`}
              >
                <div className="w-11 h-11 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
                  {isStaff ? <Stethoscope className="w-6 h-6 text-white" /> : <UserPlus className="w-6 h-6 text-white" />}
                </div>
                <div>
                  <h1 className="text-lg font-bold leading-tight">
                    {isStaff ? 'Staff & Doctor Account Registration' : 'Patient Portal Registration'}
                  </h1>
                  <p className="text-xs text-white/85 mt-0.5">
                    {isStaff
                      ? 'Apply as Doctor, Nurse, Receptionist, Pharmacist, Lab Staff, or Manager. Account activates after Admin approval & email confirmation.'
                      : 'Create your MEDIOPS account to access admissions, doctors, lab tests, medicines, and bills.'}
                  </p>
                </div>
              </div>

              <div className="p-7 space-y-5">
                {/* Account Type Toggle */}
                <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-slate-100 border border-slate-200">
                  <button
                    type="button"
                    onClick={() => {
                      setAccountType('patient');
                      setStaffSubmitted(null);
                      setError('');
                      setPasswordWarning('');
                    }}
                    className={`py-2.5 rounded-lg text-xs font-bold flex items-center justify-center gap-2 transition-colors ${
                      !isStaff ? 'bg-white text-teal-700 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <UserRound className="w-4 h-4" /> Patient Registration
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAccountType('staff');
                      setStaffSubmitted(null);
                      setError('');
                      setPasswordWarning('');
                    }}
                    className={`py-2.5 rounded-lg text-xs font-bold flex items-center justify-center gap-2 transition-colors ${
                      isStaff ? 'bg-white text-[#0B3A63] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    <Stethoscope className="w-4 h-4" /> Staff &amp; Doctor Registration
                  </button>
                </div>

                {error && (
                  <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 flex items-start gap-2.5 text-xs text-red-700 font-medium">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>{error}</span>
                  </div>
                )}

                {staffSubmitted ? (
                  <div className="p-6 rounded-2xl bg-emerald-50 border border-emerald-200 space-y-3 text-center">
                    <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
                    <h2 className="text-base font-bold text-emerald-950">Registration Sent to Hospital Admin</h2>
                    <p className="text-xs text-emerald-800 leading-relaxed max-w-md mx-auto">
                      {staffSubmitted.message}
                    </p>
                    <div className="text-xs text-slate-700 bg-white rounded-xl border border-emerald-200 p-3 max-w-sm mx-auto space-y-1">
                      <p><strong>Requested Role:</strong> {staffSubmitted.requested_role}</p>
                      <p><strong>Applicant:</strong> {staffSubmitted.full_name}</p>
                      <p><strong>Specialty / Role:</strong> {staffSubmitted.specialization}</p>
                      <p><strong>Notification Email:</strong> {staffSubmitted.email}</p>
                    </div>
                    <div className="pt-2 flex justify-center gap-2.5">
                      <Button variant="primary" size="sm" onClick={() => navigate('/login')}>
                        Go to Login Page
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => setStaffSubmitted(null)}>
                        Register Another
                      </Button>
                    </div>
                  </div>
                ) : (
                  <form onSubmit={handleSubmit} className="space-y-4">
                    {isStaff && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <SelectField
                          label="Hospital Staff Role"
                          value={form.requested_role}
                          onChange={(e) => setForm({ ...form, requested_role: e.target.value })}
                          options={[
                            { value: 'Doctor', label: 'Doctor' },
                            { value: 'Nurse', label: 'Nurse' },
                            { value: 'Receptionist', label: 'Receptionist' },
                            { value: 'Pharmacist', label: 'Pharmacist' },
                            { value: 'Lab Staff', label: 'Lab Staff' },
                            { value: 'Hospital Manager', label: 'Hospital Manager' },
                          ]}
                        />
                        <SelectField
                          label="Department"
                          value={form.department_id}
                          onChange={(e) => setForm({ ...form, department_id: e.target.value })}
                          options={
                            departments.length > 0
                              ? departments.map((d) => ({ value: String(d.id), label: d.name }))
                              : [{ value: '', label: 'General Medicine' }]
                          }
                        />
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <InputField
                        label="Full Name"
                        required
                        value={form.full_name}
                        onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                        placeholder={isStaff ? (form.requested_role === 'Doctor' ? 'e.g. Dr. Arjun Nair' : 'e.g. Priya Nair') : 'e.g. Kavya Menon'}
                      />
                      <InputField
                        label="Username"
                        required
                        value={form.username}
                        onChange={(e) => setForm({ ...form, username: e.target.value })}
                        placeholder={isStaff ? (form.requested_role === 'Doctor' ? 'e.g. dr.arjun' : 'e.g. nurse.priya') : 'e.g. patient.kavya'}
                      />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <InputField
                        label="Email Address"
                        type="email"
                        required
                        value={form.email}
                        onChange={(e) => setForm({ ...form, email: e.target.value })}
                        placeholder={isStaff ? 'staff.member@example.com' : 'kavya@example.com'}
                      />
                      <InputField
                        label="Contact Number (10 digits)"
                        required
                        maxLength={10}
                        inputMode="numeric"
                        value={form.contact_number}
                        onChange={(e) => setForm({ ...form, contact_number: e.target.value.replace(/\D/g, '').slice(0, 10) })}
                        placeholder="9876543210"
                      />
                    </div>

                    {isStaff && (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                        <InputField
                          label={form.requested_role === 'Doctor' ? 'Medical Specialization' : 'Designation / Role Focus'}
                          required={form.requested_role === 'Doctor'}
                          value={form.specialization}
                          onChange={(e) => setForm({ ...form, specialization: e.target.value })}
                          placeholder={form.requested_role === 'Doctor' ? 'e.g. Cardiology' : `e.g. Senior ${form.requested_role}`}
                        />
                        <InputField
                          label="Qualification"
                          value={form.qualification}
                          onChange={(e) => setForm({ ...form, qualification: e.target.value })}
                          placeholder={form.requested_role === 'Doctor' ? 'e.g. MBBS, MD' : 'e.g. B.Sc / B.Pharm'}
                        />
                        <InputField
                          label="Experience (Years)"
                          type="number"
                          min={0}
                          max={70}
                          value={form.experience_years}
                          onChange={(e) => setForm({ ...form, experience_years: e.target.value })}
                        />
                      </div>
                    )}

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                          Password <span className="text-red-500">*</span>
                        </label>
                        <div className="relative">
                          <input
                            type={showPassword ? 'text' : 'password'}
                            required
                            value={form.password}
                            onChange={(e) => {
                              const val = e.target.value;
                              setForm({ ...form, password: val });
                              if (passwordWarning) setPasswordWarning(getPasswordValidationError(val));
                            }}
                            placeholder="Enter a strong password"
                            className="w-full pl-3.5 pr-10 py-2 text-sm bg-white border border-slate-300 rounded-xl text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                          <button
                            type="button"
                            onClick={() => setShowPassword((s) => !s)}
                            className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                            aria-label={showPassword ? 'Hide password' : 'Show password'}
                          >
                            {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                          </button>
                        </div>
                        {passwordWarning && (
                          <p className="mt-1.5 text-xs font-medium text-red-600">{passwordWarning}</p>
                        )}
                      </div>

                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                          Re-enter Password <span className="text-red-500">*</span>
                        </label>
                        <div className="relative">
                          <input
                            type={showConfirmPassword ? 'text' : 'password'}
                            required
                            value={form.confirm_password}
                            onChange={(e) => setForm({ ...form, confirm_password: e.target.value })}
                            placeholder="Re-enter your password"
                            className="w-full pl-3.5 pr-10 py-2 text-sm bg-white border border-slate-300 rounded-xl text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                          <button
                            type="button"
                            onClick={() => setShowConfirmPassword((s) => !s)}
                            className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                            aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                          >
                            {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                          </button>
                        </div>
                      </div>
                    </div>

                    {!isStaff && (
                      <>
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                          <InputField
                            label="Age"
                            type="number"
                            required
                            value={form.age}
                            onChange={(e) => setForm({ ...form, age: e.target.value })}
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
                          <InputField
                            label="Blood Group"
                            value={form.blood_group}
                            onChange={(e) => setForm({ ...form, blood_group: e.target.value })}
                            placeholder="O+, A+, B+..."
                          />
                        </div>

                        <InputField
                          label="Residential Address"
                          required
                          value={form.address}
                          onChange={(e) => setForm({ ...form, address: e.target.value })}
                          placeholder="Street, City"
                        />
                      </>
                    )}

                    <Button
                      type="submit"
                      variant={isStaff ? 'primary' : 'teal'}
                      icon={isStaff ? Stethoscope : UserPlus}
                      loading={submitting}
                      className="w-full"
                    >
                      {isStaff ? `Submit ${form.requested_role} Registration for Admin Approval` : 'Create Patient Portal Account'}
                    </Button>
                  </form>
                )}

                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-3 text-xs text-slate-600">
                  <span className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-[#0B3A63] shrink-0" />
                    {isStaff
                      ? 'Staff & Doctor accounts activate only after Hospital Admin approval & email notification.'
                      : 'Hospital staff & doctor accounts activate after Admin approval.'}
                  </span>
                  <Link to="/login" className="text-teal-700 font-bold hover:underline shrink-0">
                    Already registered? Login
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}
