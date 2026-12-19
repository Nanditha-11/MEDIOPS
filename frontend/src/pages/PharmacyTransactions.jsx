import React, { useEffect, useState, useCallback } from 'react';
import { ArrowUpDown } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function PharmacyTransactions() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [data, setData] = useState({ medicines: [], transactions: [] });
  const [loading, setLoading] = useState(true);
  const [txnModal, setTxnModal] = useState(false);
  const [txnForm, setTxnForm] = useState({ batch_id: '', transaction_type: 'stock_out', quantity: 1, reference_note: '' });

  const canManage = [ROLES.ADMIN, ROLES.PHARMACIST].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/pharmacy');
      setData(res.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load stock transactions.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const allBatches = data.medicines.flatMap((m) =>
    m.batches.map((b) => ({ id: b.id, label: `${m.name} — Batch ${b.batch_number} (Qty: ${b.quantity})` }))
  );

  const handleTransaction = async (e) => {
    e.preventDefault();
    try {
      await api.post('/pharmacy/transactions', {
        batch_id: Number(txnForm.batch_id),
        transaction_type: txnForm.transaction_type,
        quantity: Number(txnForm.quantity),
        reference_note: txnForm.reference_note,
      });
      addToast('Stock transaction recorded.', 'success');
      setTxnModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Transaction failed.', 'error');
    }
  };

  const txnColumns = [
    { key: 'medicine_name', label: 'Medicine', render: (r) => <span className="font-semibold text-navy-950">{r.medicine_name}</span> },
    { key: 'batch_number', label: 'Batch #', render: (r) => <span className="font-mono">{r.batch_number}</span> },
    {
      key: 'transaction_type',
      label: 'Type',
      render: (r) => (
        <StatusBadge
          status={r.transaction_type === 'stock_in' ? 'available' : 'urgent'}
          label={r.transaction_type.replace('_', ' ')}
        />
      ),
    },
    { key: 'quantity', label: 'Quantity' },
    { key: 'reference_note', label: 'Reference Note' },
    { key: 'created_at', label: 'Timestamp', render: (r) => (r.created_at ? new Date(r.created_at).toLocaleString() : '—') },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Pharmacy Stock Transactions</h1>
          <p className="text-sm text-slate-500">Audit ledger of all medicine stock-in replenishments and stock-out dispensings.</p>
        </div>
        {canManage && allBatches.length > 0 && (
          <Button
            variant="primary"
            icon={ArrowUpDown}
            onClick={() => {
              setTxnForm({ batch_id: allBatches[0].id, transaction_type: 'stock_out', quantity: 1, reference_note: '' });
              setTxnModal(true);
            }}
          >
            Record Stock Movement
          </Button>
        )}
      </div>

      <DataTable columns={txnColumns} data={data.transactions} loading={loading} searchPlaceholder="Search medicine, batch, or note..." />

      <Modal isOpen={txnModal} onClose={() => setTxnModal(false)} title="Record Stock Movement" size="sm">
        <form onSubmit={handleTransaction} className="space-y-4">
          <SelectField
            label="Medicine Batch"
            value={txnForm.batch_id}
            onChange={(e) => setTxnForm({ ...txnForm, batch_id: e.target.value })}
            options={allBatches.map((b) => ({ value: b.id, label: b.label }))}
          />
          <SelectField
            label="Transaction Type"
            value={txnForm.transaction_type}
            onChange={(e) => setTxnForm({ ...txnForm, transaction_type: e.target.value })}
            options={[
              { value: 'stock_out', label: 'Stock Out (Dispense)' },
              { value: 'stock_in', label: 'Stock In (Replenish)' },
            ]}
          />
          <InputField label="Quantity" type="number" min="1" required value={txnForm.quantity} onChange={(e) => setTxnForm({ ...txnForm, quantity: e.target.value })} />
          <InputField label="Reference Note" value={txnForm.reference_note} onChange={(e) => setTxnForm({ ...txnForm, reference_note: e.target.value })} placeholder="Ward transfer, prescription #..." />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setTxnModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Confirm</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
