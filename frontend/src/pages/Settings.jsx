import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, KeyRound, Server, History } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import { getPasswordValidationError } from '../utils/validators';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';
import { InputField } from '../components/common/FormFields';

export default function Settings() {
  const { user, systemStatus, fetchSystemStatus } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '' });
  const [pwWarning, setPwWarning] = useState('');
  const [savingPw, setSavingPw] = useState(false);

  const canViewAudit = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  useEffect(() => {
    fetchSystemStatus();
  }, [fetchSystemStatus]);

  const handlePasswordChange = async (e) => {
    e.preventDefault();
    const pwErr = getPasswordValidationError(pwForm.new_password);
    if (pwErr) {
      setPwWarning(pwErr);
      return;
    }
    setPwWarning('');
    setSavingPw(true);
    try {
      await api.post('/auth/change-password', pwForm);
      addToast('Password updated successfully.', 'success');
      setPwForm({ current_password: '', new_password: '' });
    } catch (err) {
      addToast(formatApiError(err, 'Password update failed.'), 'error');
    } finally {
      setSavingPw(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Account & System Settings</h1>
          <p className="text-sm text-slate-500">Manage account security and inspect MEDIOPS runtime guardrails.</p>
        </div>
        {canViewAudit && (
          <Button variant="outline" icon={History} onClick={() => navigate('/audit-logs')}>
            View System Audit Logs
          </Button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-teal-600" /> Active User Profile
          </h3>
          <div className="grid grid-cols-2 gap-3 text-xs bg-slate-50 p-4 rounded-xl border border-slate-200">
            <div><span className="text-slate-500 block">Full Name</span><strong>{user?.full_name}</strong></div>
            <div><span className="text-slate-500 block">Role</span><strong className="text-teal-700">{user?.role}</strong></div>
            <div><span className="text-slate-500 block">Username</span><strong>{user?.username}</strong></div>
            <div><span className="text-slate-500 block">Email</span><strong>{user?.email}</strong></div>
          </div>

          <form onSubmit={handlePasswordChange} className="space-y-3 pt-2 border-t border-slate-100">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
              <KeyRound className="w-3.5 h-3.5" /> Update Password
            </h4>
            <InputField
              label="Current Password"
              type="password"
              required
              value={pwForm.current_password}
              onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
            />
            <div>
              <InputField
                label="New Password"
                type="password"
                required
                value={pwForm.new_password}
                onChange={(e) => {
                  const val = e.target.value;
                  setPwForm({ ...pwForm, new_password: val });
                  if (pwWarning) setPwWarning(getPasswordValidationError(val));
                }}
              />
              {pwWarning && (
                <p className="mt-1.5 text-xs font-medium text-red-600">{pwWarning}</p>
              )}
            </div>
            <Button type="submit" variant="primary" size="sm" loading={savingPw}>
              Change Password
            </Button>
          </form>
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
            <Server className="w-4 h-4 text-teal-600" /> Runtime Environment & AI Guardrails
          </h3>
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="font-semibold text-slate-700">Database Engine</span>
              <StatusBadge
                status={systemStatus?.database_mode === 'postgresql' ? 'connected' : 'simulated'}
                label={systemStatus?.database_mode === 'postgresql' ? 'PostgreSQL + pgvector' : 'SQLite Dev Fallback'}
              />
            </div>
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="font-semibold text-slate-700">Local LLM (Ollama)</span>
              <StatusBadge
                status={systemStatus?.ai_mode === 'ollama' ? 'connected' : 'simulated'}
                label={systemStatus?.ai_mode === 'ollama' ? 'Ollama Connected' : 'Simulated (Ollama Offline)'}
              />
            </div>
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="font-semibold text-slate-700">Clinical Safety Policy</span>
              <StatusBadge status="active" label="Enforced (No Autonomous Diagnosis)" />
            </div>
            <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <span className="font-semibold text-slate-700">Demonstration Dataset</span>
              <StatusBadge status="pending" label="Synthetic Sample Data" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
