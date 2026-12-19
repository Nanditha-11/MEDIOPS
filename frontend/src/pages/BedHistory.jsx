import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { BedDouble, Eye } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Button from '../components/common/Button';
import Modal from '../components/common/Modal';

const fmtShort = (iso) => {
  if (!iso) return 'Active';
  return new Date(iso).toLocaleString(undefined, {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
};

const shortNote = (note) => {
  if (!note) return 'Standard ward stay';
  if (note.includes('AI Supervisor')) return 'AI Supervisor Approved';
  return note.length > 36 ? `${note.slice(0, 36)}...` : note;
};

export default function BedHistory() {
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [allocations, setAllocations] = useState([]);
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [detailRow, setDetailRow] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/beds/allocations');
      setAllocations(res.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load bed allocation history.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const filtered = statusFilter === 'all' ? allocations : allocations.filter((r) => r.status === statusFilter);

  const columns = [
    {
      key: 'bed_number',
      label: 'Bed #',
      nowrap: true,
      render: (r) => (
        <span className="px-2 py-0.5 rounded-md bg-navy-50 border border-navy-200 font-mono text-xs font-bold text-navy-900">
          {r.bed_number}
        </span>
      ),
    },
    { key: 'ward_name', label: 'Ward', nowrap: true },
    {
      key: 'patient_name',
      label: 'Patient',
      nowrap: true,
      render: (r) => <span className="font-semibold text-navy-950">{r.patient_name}</span>,
    },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    { key: 'allocated_at', label: 'Allocated', nowrap: true, render: (r) => <span className="text-xs text-slate-600">{fmtShort(r.allocated_at)}</span> },
    { key: 'released_at', label: 'Released', nowrap: true, render: (r) => <span className="text-xs text-slate-600">{fmtShort(r.released_at)}</span> },
    {
      key: 'notes',
      label: 'Summary',
      render: (r) => (
        <span className="text-xs text-slate-600" title={r.notes || ''}>
          {shortNote(r.notes)}
        </span>
      ),
    },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) => (
        <Button variant="outline" size="xs" icon={Eye} onClick={() => setDetailRow(r)}>
          View
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Bed Allocation History</h1>
          <p className="text-sm text-slate-500">Audit log of ward bed admissions and releases.</p>
        </div>
        <Button variant="primary" icon={BedDouble} onClick={() => navigate('/beds')}>
          Back to Beds & Wards
        </Button>
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        loading={loading}
        searchPlaceholder="Search bed, ward, or patient..."
        filterSlot={
          <div className="flex items-center gap-1.5">
            {[
              { key: 'all', label: `All (${allocations.length})` },
              { key: 'active', label: `Active (${allocations.filter((a) => a.status === 'active').length})` },
              { key: 'released', label: `Released (${allocations.filter((a) => a.status === 'released').length})` },
            ].map((tab) => (
              <button
                key={tab.key}
                type="button"
                onClick={() => setStatusFilter(tab.key)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  statusFilter === tab.key
                    ? 'bg-navy-900 text-white border-navy-900'
                    : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-100'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        }
      />

      <Modal isOpen={Boolean(detailRow)} onClose={() => setDetailRow(null)} title={`Allocation Details — ${detailRow?.bed_number || ''}`} size="sm">
        {detailRow && (
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
              <div><span className="text-slate-500 block">Patient</span><strong>{detailRow.patient_name}</strong></div>
              <div><span className="text-slate-500 block">Status</span><StatusBadge status={detailRow.status} /></div>
              <div><span className="text-slate-500 block">Ward</span><strong>{detailRow.ward_name}</strong></div>
              <div><span className="text-slate-500 block">Bed #</span><strong>{detailRow.bed_number}</strong></div>
              <div><span className="text-slate-500 block">Allocated At</span><strong>{detailRow.allocated_at ? new Date(detailRow.allocated_at).toLocaleString() : '—'}</strong></div>
              <div><span className="text-slate-500 block">Released At</span><strong>{detailRow.released_at ? new Date(detailRow.released_at).toLocaleString() : 'Currently Active'}</strong></div>
            </div>
            <div className="p-3.5 rounded-xl border border-slate-200 bg-white">
              <span className="text-slate-500 block font-semibold mb-1">Full Notes</span>
              <p className="text-slate-700 leading-relaxed">{detailRow.notes || 'No extra notes recorded.'}</p>
            </div>
            <div className="flex justify-end">
              <Button variant="primary" size="sm" onClick={() => setDetailRow(null)}>Close</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
