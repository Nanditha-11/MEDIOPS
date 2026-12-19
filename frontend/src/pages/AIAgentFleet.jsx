import React, { useEffect, useState, useCallback } from 'react';
import { Cpu, Radar, Eye } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';
import Modal from '../components/common/Modal';

export default function AIAgentFleet() {
  const { addToast } = useToast();
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [runningScan, setRunningScan] = useState(false);
  const [inspectRun, setInspectRun] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/supervisor/overview');
      setOverview(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load AI agents.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const triggerOperationalScan = async () => {
    setRunningScan(true);
    try {
      const { data } = await api.post('/supervisor/operational-scan');
      addToast(`Hospital operational scan ${data.run_code} finished.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Operational scan failed.', 'error');
    } finally {
      setRunningScan(false);
    }
  };

  if (loading && !overview) {
    return <p className="p-10 text-center text-sm text-slate-500">Loading AI Agent Fleet...</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">AI Agent Fleet & Execution History</h1>
          <p className="text-sm text-slate-500">Monitor all 11 controlled LangGraph agents, run hospital-wide scans, and inspect past runs.</p>
        </div>
        <Button variant="teal" icon={Radar} loading={runningScan} onClick={triggerOperationalScan}>
          Run Hospital Operational Scan
        </Button>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
        <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
          <Cpu className="w-4 h-4 text-teal-600" /> Registered LangGraph Agents (11 Controlled Agents)
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {(overview?.agents || []).map((ag) => (
            <div key={ag.name} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50 flex items-start justify-between gap-2">
              <div>
                <p className="text-xs font-bold text-navy-950">{ag.name}</p>
                <p className="text-[11px] text-slate-600 mt-0.5">{ag.role}</p>
              </div>
              <StatusBadge status={ag.status} />
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
        <h3 className="text-sm font-bold text-navy-950">Agent Execution History</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 uppercase">
                <th className="py-2.5 pr-3">Run Code</th>
                <th className="py-2.5 pr-3">Workflow</th>
                <th className="py-2.5 pr-3">AI Mode</th>
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5 pr-3">Started</th>
                <th className="py-2.5">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(overview?.runs || []).map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="py-3 pr-3 font-mono font-bold text-navy-900">{r.run_code}</td>
                  <td className="py-3 pr-3 capitalize">{(r.workflow_type || 'workflow').replace(/_/g, ' ')}</td>
                  <td className="py-3 pr-3"><StatusBadge status={r.ai_mode} /></td>
                  <td className="py-3 pr-3"><StatusBadge status={r.status} /></td>
                  <td className="py-3 pr-3 text-slate-500">{r.started_at ? new Date(r.started_at).toLocaleString() : '—'}</td>
                  <td className="py-3">
                    <Button variant="soft" size="xs" icon={Eye} onClick={() => setInspectRun(r)}>
                      Inspect Steps
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <Modal isOpen={Boolean(inspectRun)} onClose={() => setInspectRun(null)} title={`Workflow Run: ${inspectRun?.run_code || ''}`} size="lg">
        {inspectRun && (
          <div className="space-y-3">
            {(inspectRun.timeline || []).map((step, i) => (
              <div key={i} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                <div className="flex items-center justify-between">
                  <strong className="text-navy-950">{i + 1}. {step.step}</strong>
                  <StatusBadge status={step.status} />
                </div>
                <p className="text-slate-600 mt-1">{step.detail}</p>
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  );
}
