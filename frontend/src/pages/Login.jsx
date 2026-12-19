import React, { useEffect, useState } from 'react';
import { useNavigate, useParams, Navigate, Link } from 'react-router-dom';
import {
  Eye, EyeOff, Lock, Mail, AlertCircle, CheckCircle2, LogIn,
  ArrowLeft, ShieldCheck, Stethoscope, Pill, UserRound, Activity,
  ClipboardList, FlaskConical, Building2, Sparkles, ChevronDown,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { DEMO_DOCTOR_USERS, DEMO_PATIENT_USERS, ROLE_PORTALS, ROLES, getHomeRouteForRole } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import { getPasswordValidationError } from '../utils/validators';
import PublicNavbar from '../components/layout/PublicNavbar';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import api from '../services/api';
import hospitalHeroImg from '../assets/mediops-hospital.jpg';

const ROLE_ICONS = {
  admin: ShieldCheck,
  doctor: Stethoscope,
  pharmacist: Pill,
  patient: UserRound,
  nurse: Activity,
  receptionist: ClipboardList,
  'lab-staff': FlaskConical,
  'hospital-manager': Building2,
};

const ORDERED_ROLES = [
  'admin',
  'patient',
  'doctor',
  'receptionist',
  'nurse',
  'pharmacist',
  'lab-staff',
  'hospital-manager',
]
  .map((slug) => ROLE_PORTALS.find((p) => p.slug === slug))
  .filter(Boolean);

const EMAIL_RE = /^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$/i;

export default function Login() {
  const { roleSlug } = useParams();
  const { user, login } = useAuth();
  const navigate = useNavigate();

  const [selectedRoleSlug, setSelectedRoleSlug] = useState(
    roleSlug && ROLE_PORTALS.some((p) => p.slug === roleSlug) ? roleSlug : '',
  );
  const [roleAccounts, setRoleAccounts] = useState([]);
  const [selectedAccountUsername, setSelectedAccountUsername] = useState('');

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState('');
  const [passwordWarning, setPasswordWarning] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Forgot Password via Email OTP (OTP used ONLY for resetting forgotten password)
  const [forgotOpen, setForgotOpen] = useState(false);
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotOtp, setForgotOtp] = useState('');
  const [forgotNewPassword, setForgotNewPassword] = useState('');
  const [forgotConfirmPassword, setForgotConfirmPassword] = useState('');
  const [forgotStep, setForgotStep] = useState(1);
  const [forgotMsg, setForgotMsg] = useState('');
  const [forgotErr, setForgotErr] = useState('');
  const [forgotPasswordWarning, setForgotPasswordWarning] = useState('');
  const [forgotBusy, setForgotBusy] = useState(false);

  useEffect(() => {
    if (roleSlug && ROLE_PORTALS.some((p) => p.slug === roleSlug)) {
      setSelectedRoleSlug(roleSlug);
    } else if (!roleSlug) {
      setSelectedRoleSlug('');
    }
    setSelectedAccountUsername('');
    setIdentifier('');
    setPassword('');
    setError('');
    setPasswordWarning('');
  }, [roleSlug]);

  const activePortal = ROLE_PORTALS.find((p) => p.slug === selectedRoleSlug) || null;
  const PortalIcon = activePortal ? ROLE_ICONS[activePortal.slug] || ShieldCheck : ShieldCheck;
  const isPatientPortal = activePortal?.role === ROLES.PATIENT;

  useEffect(() => {
    if (!activePortal) {
      setRoleAccounts([]);
      return undefined;
    }
    let active = true;
    api
      .get('/auth/role-accounts', { params: { role: activePortal.role } })
      .then(({ data }) => {
        if (active && Array.isArray(data) && data.length > 0) {
          setRoleAccounts(
            data.map((a) => ({
              code: a.code,
              name: a.full_name,
              role: a.subtitle || activePortal.role,
              username: a.username,
              password: (a.email || '').endsWith('@mediops.local') ? 'Password@123' : '',
            })),
          );
        } else if (active) {
          setRoleAccounts(
            activePortal.role === ROLES.DOCTOR
              ? DEMO_DOCTOR_USERS
              : activePortal.role === ROLES.PATIENT
              ? DEMO_PATIENT_USERS
              : [{ name: activePortal.role, role: activePortal.role, username: activePortal.demoUsername, password: activePortal.demoPassword }],
          );
        }
      })
      .catch(() => {
        if (!active) return;
        setRoleAccounts(
          activePortal.role === ROLES.DOCTOR
            ? DEMO_DOCTOR_USERS
            : activePortal.role === ROLES.PATIENT
            ? DEMO_PATIENT_USERS
            : [{ name: activePortal.role, role: activePortal.role, username: activePortal.demoUsername, password: activePortal.demoPassword }],
        );
      });
    return () => {
      active = false;
    };
  }, [activePortal?.role, activePortal?.demoUsername, activePortal?.demoPassword]);

  if (user) {
    return <Navigate to={getHomeRouteForRole(user.role)} replace />;
  }

  const handleRoleChange = (slug) => {
    setSelectedRoleSlug(slug);
    setSelectedAccountUsername('');
    setIdentifier('');
    setPassword('');
    setError('');
    setPasswordWarning('');
  };

  const handleAccountSelect = (uname) => {
    setSelectedAccountUsername(uname);
    const chosen = roleAccounts.find((a) => a.username === uname);
    if (chosen) {
      setIdentifier(chosen.username);
      setPassword(chosen.password || '');
    } else {
      setIdentifier('');
      setPassword('');
    }
    setError('');
    setPasswordWarning('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setPasswordWarning('');

    if (!activePortal) {
      setError('Please select a role from the Roles dropdown first.');
      return;
    }
    if (!identifier.trim()) {
      setError('Please enter your email address or username.');
      return;
    }
    const pwErr = getPasswordValidationError(password);
    if (pwErr) {
      setPasswordWarning(pwErr);
      return;
    }

    setSubmitting(true);
    try {
      const loggedInUser = await login(identifier.trim(), password, rememberMe);
      navigate(getHomeRouteForRole(loggedInUser.role), { replace: true });
    } catch (err) {
      setError(formatApiError(err, 'Invalid credentials. Please verify your username/email and password.'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleForgotSendOtp = async (e) => {
    e.preventDefault();
    setForgotErr('');
    setForgotMsg('');
    if (!EMAIL_RE.test(forgotEmail.trim())) {
      setForgotErr('Please enter a valid registered email address.');
      return;
    }
    setForgotBusy(true);
    try {
      const { data } = await api.post('/auth/otp/send', {
        email: forgotEmail.trim(),
        purpose: 'password_reset',
      });
      setForgotMsg(data.message || '6-digit password reset OTP sent to your email.');
      setForgotStep(2);
    } catch (err) {
      setForgotErr(formatApiError(err, 'Could not send reset OTP.'));
    } finally {
      setForgotBusy(false);
    }
  };

  const handleForgotResetSubmit = async (e) => {
    e.preventDefault();
    setForgotErr('');
    setForgotPasswordWarning('');
    if (!/^\d{6}$/.test(forgotOtp.trim())) {
      setForgotErr('Please enter the 6-digit OTP.');
      return;
    }
    const pwErr = getPasswordValidationError(forgotNewPassword);
    if (pwErr) {
      setForgotPasswordWarning(pwErr);
      return;
    }
    if (forgotNewPassword !== forgotConfirmPassword) {
      setForgotErr('New password and Re-enter password do not match.');
      return;
    }
    setForgotBusy(true);
    try {
      const { data } = await api.post('/auth/reset-password-otp', {
        email: forgotEmail.trim(),
        otp: forgotOtp.trim(),
        new_password: forgotNewPassword,
        confirm_password: forgotConfirmPassword,
      });
      setForgotMsg(data.message || 'Password updated successfully.');
      setForgotStep(3);
    } catch (err) {
      setForgotErr(formatApiError(err, 'OTP verification or password reset failed.'));
    } finally {
      setForgotBusy(false);
    }
  };

  return (
    <div
      className="min-h-screen bg-cover bg-center bg-fixed flex flex-col"
      style={{ backgroundImage: `url(${hospitalHeroImg})` }}
    >
      <div className="flex flex-col min-h-screen">
        <PublicNavbar />

        <main className="flex-1 flex flex-col items-center justify-center px-4 py-10">
          <div className="w-full max-w-md space-y-4">
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-200 shadow-sm text-xs font-semibold text-slate-700 hover:text-[#0B3A63]"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> Back to MEDIOPS Home
            </Link>

            <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl overflow-hidden">
              {/* Dynamic Portal Header */}
              <div
                className={`px-7 py-5 border-b border-slate-200 flex items-center gap-3.5 transition-colors ${
                  isPatientPortal ? 'bg-teal-600 text-white' : 'bg-[#0B3A63] text-white'
                }`}
              >
                <div className="w-11 h-11 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
                  <PortalIcon className="w-6 h-6 text-white" />
                </div>
                <div>
                  <h1 className="text-lg font-bold leading-tight">
                    {activePortal ? activePortal.title : 'MEDIOPS Portal Login'}
                  </h1>
                  <p className="text-xs text-white/80 mt-0.5">
                    {activePortal
                      ? activePortal.subtitle
                      : 'Select your role below to sign in to MEDIOPS.'}
                  </p>
                </div>
              </div>

              <div className="p-7 space-y-4">
                {error && (
                  <div className="p-3.5 rounded-xl bg-red-50 border border-red-200 flex items-start gap-2.5 text-xs text-red-700 font-medium">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>{error}</span>
                  </div>
                )}

                <form onSubmit={handleSubmit} className="space-y-4">
                  {/* Role Dropdown */}
                  <div>
                    <label htmlFor="role-select" className="block text-xs font-bold text-slate-700 mb-1.5">
                      Roles <span className="text-red-500">*</span>
                    </label>
                    <div className="relative">
                      <select
                        id="role-select"
                        value={selectedRoleSlug}
                        onChange={(e) => handleRoleChange(e.target.value)}
                        className="w-full appearance-none pl-3.5 pr-10 py-2.5 text-sm font-semibold bg-slate-50/80 border border-slate-300 rounded-xl text-[#0B3A63] focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                      >
                        <option value="">-- Select Role --</option>
                        {ORDERED_ROLES.map((portal) => (
                          <option key={portal.slug} value={portal.slug}>
                            {portal.role}
                          </option>
                        ))}
                      </select>
                      <ChevronDown className="w-4 h-4 text-slate-500 absolute right-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    </div>
                  </div>

                  {/* Account Selector Dropdown whenever selected Role has multiple accounts */}
                  {activePortal && roleAccounts.length > 1 && (
                    <div>
                      <label htmlFor="role-account-select" className="block text-xs font-bold text-slate-700 mb-1.5">
                        {activePortal.role} Account ({roleAccounts.length} Accounts)
                      </label>
                      <div className="relative">
                        <select
                          id="role-account-select"
                          value={selectedAccountUsername}
                          onChange={(e) => handleAccountSelect(e.target.value)}
                          className="w-full appearance-none pl-3.5 pr-10 py-2.5 text-sm bg-sky-50/60 border border-sky-200 rounded-xl text-[#0B3A63] font-medium focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                        >
                          <option value="">Choose a {activePortal.role.toLowerCase()} to quick-fill or type below...</option>
                          {roleAccounts.map((acc) => (
                            <option key={acc.username} value={acc.username}>
                              {acc.name} ({acc.role}) — {acc.username}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="w-4 h-4 text-slate-500 absolute right-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                      </div>
                    </div>
                  )}

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      Email or Username
                    </label>
                    <div className="relative">
                      <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={identifier}
                        onChange={(e) => setIdentifier(e.target.value)}
                        placeholder={activePortal ? `e.g. ${activePortal.demoUsername}` : 'Enter email or username'}
                        className="w-full pl-10 pr-3.5 py-2.5 text-sm bg-slate-50/70 border border-slate-300 rounded-xl text-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                        autoComplete="username"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">Password</label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => {
                          const val = e.target.value;
                          setPassword(val);
                          if (passwordWarning) setPasswordWarning(getPasswordValidationError(val));
                        }}
                        placeholder="Enter your password"
                        className="w-full pl-10 pr-10 py-2.5 text-sm bg-slate-50/70 border border-slate-300 rounded-xl text-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                        autoComplete="current-password"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((s) => !s)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 p-1"
                        aria-label={showPassword ? 'Hide password' : 'Show password'}
                      >
                        {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                    </div>
                    {passwordWarning && (
                      <p className="mt-1.5 text-xs font-medium text-red-600">{passwordWarning}</p>
                    )}
                  </div>

                  <div className="flex items-center justify-between text-xs">
                    <label className="flex items-center gap-2 text-slate-600 cursor-pointer font-medium">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                      />
                      Remember me
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setForgotMsg('');
                        setForgotErr('');
                        setForgotOtp('');
                        setForgotNewPassword('');
                        setForgotConfirmPassword('');
                        setForgotStep(1);
                        setForgotOpen(true);
                      }}
                      className="text-teal-700 hover:text-teal-900 font-semibold hover:underline"
                    >
                      Forgot password?
                    </button>
                  </div>

                  <Button
                    type="submit"
                    variant={isPatientPortal ? 'teal' : 'primary'}
                    icon={LogIn}
                    loading={submitting}
                    className="w-full"
                  >
                    {activePortal ? `Sign In as ${activePortal.role}` : 'Sign In to MEDIOPS'}
                  </Button>
                </form>

                {/* Role-Focused Quick Demo Helper */}
                {activePortal && (
                  <div className="pt-4 border-t border-slate-200 space-y-2.5">
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span className="font-bold uppercase tracking-wider">Demo Accounts</span>
                      <span>Pass: Password@123</span>
                    </div>

                    {roleAccounts.length > 1 ? (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-40 overflow-y-auto pr-0.5">
                        {roleAccounts.map((acc) => (
                          <button
                            key={acc.username}
                            type="button"
                            onClick={() => handleAccountSelect(acc.username)}
                            className={`text-left p-2.5 rounded-xl border transition-colors ${
                              selectedAccountUsername === acc.username
                                ? 'border-teal-600 bg-teal-50/60'
                                : 'border-slate-200 bg-slate-50 hover:border-teal-500 hover:bg-teal-50/40'
                            }`}
                          >
                            <p className="text-xs font-bold text-[#0B3A63] truncate">{acc.name}</p>
                            <p className="text-[11px] text-slate-500 font-mono truncate">
                              {acc.username} • {acc.role}
                            </p>
                          </button>
                        ))}
                      </div>
                    ) : (
                      <Button
                        variant="soft"
                        size="sm"
                        icon={Sparkles}
                        onClick={() => {
                          const acc = roleAccounts[0];
                          setIdentifier(acc?.username || activePortal.demoUsername);
                          setPassword(acc?.password || activePortal.demoPassword);
                          setError('');
                        }}
                        className="w-full"
                      >
                        Autofill Demo {activePortal.role} ({roleAccounts[0]?.username || activePortal.demoUsername})
                      </Button>
                    )}
                  </div>
                )}

                <p className="text-center text-xs text-slate-500 pt-1">
                  New patient?{' '}
                  <Link to="/register" className="text-teal-700 font-bold hover:underline">
                    Create Patient Account
                  </Link>
                </p>
              </div>
            </div>
          </div>
        </main>
      </div>

      {/* Forgot Password Modal: OTP used ONLY here to reset password */}
      <Modal
        isOpen={forgotOpen}
        onClose={() => setForgotOpen(false)}
        title="Reset Password via Email OTP"
        subtitle="Enter your registered email to receive a 6-digit Brevo OTP and set a new password."
        size="sm"
      >
        {forgotStep === 1 && (
          <form onSubmit={handleForgotSendOtp} className="space-y-4">
            <p className="text-xs text-slate-600 leading-relaxed">
              Enter your registered email address to receive a 6-digit password reset OTP.
            </p>
            <input
              type="email"
              required
              value={forgotEmail}
              onChange={(e) => setForgotEmail(e.target.value)}
              placeholder="you@example.com"
              className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {forgotErr && <p className="text-xs text-red-600 font-medium">{forgotErr}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setForgotOpen(false)}>Close</Button>
              <Button type="submit" variant="primary" size="sm" loading={forgotBusy}>Send Reset OTP</Button>
            </div>
          </form>
        )}
        {forgotStep === 2 && (
          <form onSubmit={handleForgotResetSubmit} className="space-y-4">
            {forgotMsg && (
              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>{forgotMsg}</span>
              </div>
            )}
            <input
              type="text"
              maxLength={6}
              inputMode="numeric"
              required
              value={forgotOtp}
              onChange={(e) => setForgotOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              placeholder="Enter 6-digit OTP"
              className="w-full px-3.5 py-2 text-sm font-mono tracking-widest border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <div>
              <input
                type="password"
                required
                value={forgotNewPassword}
                onChange={(e) => {
                  const val = e.target.value;
                  setForgotNewPassword(val);
                  if (forgotPasswordWarning) setForgotPasswordWarning(getPasswordValidationError(val));
                }}
                placeholder="New password"
                className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              {forgotPasswordWarning && (
                <p className="mt-1.5 text-xs font-medium text-red-600">{forgotPasswordWarning}</p>
              )}
            </div>
            <input
              type="password"
              required
              value={forgotConfirmPassword}
              onChange={(e) => setForgotConfirmPassword(e.target.value)}
              placeholder="Re-enter new password"
              className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            {forgotErr && <p className="text-xs text-red-600 font-medium">{forgotErr}</p>}
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setForgotStep(1)}>Back</Button>
              <Button type="submit" variant="teal" size="sm" loading={forgotBusy}>Reset Password</Button>
            </div>
          </form>
        )}
        {forgotStep === 3 && (
          <div className="space-y-4">
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{forgotMsg}</span>
            </div>
            <div className="flex justify-end">
              <Button variant="primary" size="sm" onClick={() => setForgotOpen(false)}>Sign In Now</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
