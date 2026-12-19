import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bot, Play, ShieldCheck, CheckCircle2, Clock, AlertTriangle, Activity, Cpu,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import StatCard from '../components/common/StatCard';
import StatusBadge from '../components/common/StatusBadge';
import ApprovalPanel from '../components/common/ApprovalPanel';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function AISupervisor() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [overview, setOverview] = useState(null);
  const [monitorStatus, setMonitorStatus] = useState(null);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [runningWorkflow, setRunningWorkflow] = useState(false);
  const [runningMonitor, setRunningMonitor] = useState(false);
  const [selectedRun, setSelectedRun] = useState(null);

  const [wfForm, setWfForm] = useState({
    patient_id: '',
    preferred_ward_type: 'ICU',
    required_specialty: 'Cardiology',
    urgency_note: 'Emergency patient requires immediate monitored bed placement',
  });

  const canApprove = [ROLES.ADMIN, ROLES.DOCTOR, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [ovRes, pRes, monRes] = await Promise.all([
        api.get('/supervisor/overview'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/supervisor/monitor/status').catch(() => ({ data: null })),
      ]);
      setOverview(ovRes.data);
      setPatients(pRes.data);
      if (monRes.data) setMonitorStatus(monRes.data);
      if (pRes.data.length && !wfForm.patient_id) {
        setWfForm((f) => ({ ...f, patient_id: pRes.data[0].id }));
      }
      if (ovRes.data.runs?.length && !selectedRun) {
        setSelectedRun(ovRes.data.runs[0]);
      } else if (selectedRun) {
        const updated = ovRes.data.runs?.find((r) => r.id === selectedRun.id);
        if (updated) setSelectedRun(updated);
      }
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load AI Supervisor.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const triggerEmergencyWorkflow = async (e) => {
    e.preventDefault();
    if (!wfForm.patient_id) {
      addToast('Please select a patient.', 'warning');
      return;
    }
    setRunningWorkflow(true);
    try {
      const selectedPatient = patients.find((p) => String(p.id) === String(wfForm.patient_id));
      const { data } = await api.post('/supervisor/emergency-bed-workflow', {
        patient_id: Number(wfForm.patient_id),
        visit_id: selectedPatient?.latest_visit_id || null,
        preferred_ward_type: wfForm.preferred_ward_type,
        required_specialty: wfForm.required_specialty,
        urgency_note: wfForm.urgency_note,
      });
      setSelectedRun(data);
      addToast(`Supervisor workflow ${data.run_code} completed orchestration. Awaiting human approval.`, 'info');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Workflow execution failed.', 'error');
    } finally {
      setRunningWorkflow(false);
    }
  };

  const handleApprove = async (approvalId, notes) => {
    try {
      const { data } = await api.post(`/supervisor/approvals/${approvalId}/approve`, { reviewer_notes: notes });
      addToast(`Plan approved & executed: ${data.executed?.join(', ') || 'Updated'}`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Approval failed.', 'error');
    }
  };

  const handleReject = async (approvalId, notes) => {
    try {
      await api.post(`/supervisor/approvals/${approvalId}/reject`, { reviewer_notes: notes });
      addToast('Plan rejected. Database records were not modified.', 'warning');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Rejection failed.', 'error');
    }
  };

  const triggerMonitorSweep = async () => {
    setRunningMonitor(true);
    try {
      const { data } = await api.post('/supervisor/monitor/run-once');
      setMonitorStatus(data);
      addToast(`Continuous monitor sweep completed (${data.last_alerts?.length || 0} alert(s), ${data.last_reminders_sent || 0} reminder(s)).`, 'info');
      loadData();
    } catch (err) {
      addToast(err, 'error');
    } finally {
      setRunningMonitor(false);
    }
  };

  if (loading && !overview) {
    return <p className="p-10 text-center text-sm text-slate-500">Loading AI Supervisor Workflow...</p>;
  }

  const metrics = overview?.metrics || {};
  const isSimulated = overview?.ai_mode !== 'ollama';

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h1 className="text-2xl font-bold text-navy-950">AI Supervisor Workflow & Approvals</h1>
            <StatusBadge
              status={isSimulated ? 'simulated' : 'connected'}
              label={isSimulated ? 'Simulated LLM Mode (Ollama Offline)' : `Ollama Connected (${overview?.ollama_detail})`}
            />
          </div>
          <p className="text-sm text-slate-500 mt-1">
            Launch Emergency Bed Placement orchestration and review human-in-the-loop operational proposals.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {canApprove && (
            <Button variant="teal" icon={Activity} loading={runningMonitor} onClick={triggerMonitorSweep}>
              Run Monitor Sweep
            </Button>
          )}
          <Button variant="outline" icon={Cpu} onClick={() => navigate('/ai-agents')}>
            View Agent Fleet & History
          </Button>
        </div>
      </div>

      {monitorStatus && (
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2.5">
            <StatusBadge status="online" label={`Auto-Monitor Active (${monitorStatus.interval_seconds || 60}s)`} />
            <span className="text-slate-600">
              Cycles: <strong>{monitorStatus.cycles_run || 0}</strong> • Last run:{' '}
              <strong>{monitorStatus.last_run_at ? new Date(monitorStatus.last_run_at).toLocaleTimeString() : 'Scheduled'}</strong>
            </span>
          </div>
          {monitorStatus.last_alerts?.length > 0 && (
            <span className="text-amber-800 font-semibold">
              {monitorStatus.last_alerts.length} active condition alert(s) detected
            </span>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard title="Active Workflows" value={metrics.active_workflows ?? 0} subtitle="Running or awaiting approval" icon={Activity} tone="teal" />
        <StatCard title="Completed Workflows" value={metrics.completed_workflows ?? 0} subtitle="Approved & executed" icon={CheckCircle2} tone="green" />
        <StatCard title="Pending Human Approvals" value={metrics.pending_approvals ?? 0} subtitle="Requires authorized sign-off" icon={Clock} tone="amber" />
        <StatCard title="Failed / Rejected" value={metrics.failed_workflows ?? 0} subtitle="Halted without DB mutation" icon={AlertTriangle} tone="red" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <form
          onSubmit={triggerEmergencyWorkflow}
          className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4 h-fit"
        >
          <div className="flex items-center gap-2">
            <Bot className="w-5 h-5 text-teal-600" />
            <h3 className="text-sm font-bold text-navy-950">Emergency Bed Placement Workflow</h3>
          </div>
          <p className="text-xs text-slate-500 leading-relaxed">
            LangGraph Supervisor coordinates Bed Allocation, Doctor Assignment, and Staff Scheduling agents before requesting human approval.
          </p>

          <SelectField
            label="Emergency Patient"
            required
            value={wfForm.patient_id}
            onChange={(e) => setWfForm({ ...wfForm, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <div className="grid grid-cols-2 gap-3">
            <SelectField
              label="Preferred Ward"
              value={wfForm.preferred_ward_type}
              onChange={(e) => setWfForm({ ...wfForm, preferred_ward_type: e.target.value })}
              options={[
                { value: 'ICU', label: 'ICU' },
                { value: 'Emergency', label: 'Emergency Bay' },
                { value: 'General', label: 'General Ward' },
                { value: 'Surgical', label: 'Surgical Step-Down' },
              ]}
            />
            <SelectField
              label="Required Specialty"
              value={wfForm.required_specialty}
              onChange={(e) => setWfForm({ ...wfForm, required_specialty: e.target.value })}
              options={[
                { value: 'Cardiology', label: 'Cardiology' },
                { value: 'Emergency Medicine', label: 'Emergency Medicine' },
                { value: 'General Medicine', label: 'General Medicine' },
                { value: 'Orthopedics', label: 'Orthopedics' },
              ]}
            />
          </div>
          <InputField
            label="Operational Context / Note"
            required
            value={wfForm.urgency_note}
            onChange={(e) => setWfForm({ ...wfForm, urgency_note: e.target.value })}
          />
          <Button type="submit" variant="primary" icon={Play} loading={runningWorkflow} className="w-full">
            Start Emergency Bed Workflow
          </Button>
        </form>

        <div className="lg:col-span-3 bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h3 className="text-sm font-bold text-navy-950">Step-by-Step LangGraph Execution Timeline</h3>
              <p className="text-xs text-slate-500">
                {selectedRun
                  ? `${selectedRun.run_code || 'RUN'} • ${(selectedRun.workflow_type || 'emergency_bed_placement').replace(/_/g, ' ')}`
                  : 'Trigger a workflow on the left'}
              </p>
            </div>
            {selectedRun && <StatusBadge status={selectedRun.status} />}
          </div>

          {!selectedRun ? (
            <div className="p-10 text-center text-xs text-slate-400">
              No workflow run selected yet. Start the Emergency Bed Placement workflow to watch live agent steps.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="relative pl-6 space-y-3.5 before:content-[''] before:absolute before:left-2.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-slate-200">
                {(selectedRun.timeline || []).map((step, i) => (
                  <div key={i} className="relative">
                    <span
                      className={`absolute -left-6 top-1 w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold border ${
                        step.status === 'completed'
                          ? 'bg-emerald-50 border-emerald-500 text-emerald-700'
                          : step.status === 'rejected'
                          ? 'bg-red-50 border-red-500 text-red-700'
                          : 'bg-amber-50 border-amber-500 text-amber-700'
                      }`}
                    >
                      {i + 1}
                    </span>
                    <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-navy-950">{step.step}</span>
                        <StatusBadge status={step.status} />
                      </div>
                      <p className="text-xs text-slate-700 mt-1">{step.detail}</p>
                    </div>
                  </div>
                ))}
              </div>

              {selectedRun.conflicts && selectedRun.conflicts.length > 0 && (
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900 space-y-1">
                  <p className="font-bold">Operational Conflicts Detected:</p>
                  <ul className="list-disc pl-4">
                    {selectedRun.conflicts.map((c, ci) => (
                      <li key={ci}>{c}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-3">
        <h2 className="text-lg font-bold text-navy-950 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-teal-600" /> Human Approval Queue
        </h2>
        <ApprovalPanel
          approvals={overview?.approvals || []}
          onApprove={handleApprove}
          onReject={handleReject}
          canApprove={canApprove}
        />
      </div>
    </div>
  );
}
