import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, ArrowUpDown, AlertTriangle, History } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField } from '../components/common/FormFields';

export default function Pharmacy() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState({ medicines: [], alerts: [] });
  const [loading, setLoading] = useState(true);

  const [medModal, setMedModal] = useState(false);
  const [medForm, setMedForm] = useState({ name: '', category: 'Antibiotic', unit: 'vials', reorder_level: 30, unit_price: 50 });

  const [batchModal, setBatchModal] = useState(false);
  const [batchForm, setBatchForm] = useState({ medicine_id: '', batch_number: '', quantity: 50, expiry_date: '', supplier_name: '' });

  const [txnModal, setTxnModal] = useState(null);
  const [txnForm, setTxnForm] = useState({ transaction_type: 'stock_out', quantity: 1, reference_note: '' });
  const [reconcileModal, setReconcileModal] = useState(null);
  const [reconcileForm, setReconcileForm] = useState({ physical_quantity: 0, reason: '' });

  const canManage = [ROLES.ADMIN, ROLES.PHARMACIST].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/pharmacy');
      setData(res.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load pharmacy inventory.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleAddMedicine = async (e) => {
    e.preventDefault();
    try {
      await api.post('/pharmacy/medicines', {
        ...medForm,
        reorder_level: Number(medForm.reorder_level),
        unit_price: Number(medForm.unit_price),
      });
      addToast('Medicine added to catalogue.', 'success');
      setMedModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to add medicine.', 'error');
    }
  };

  const handleAddBatch = async (e) => {
    e.preventDefault();
    try {
      await api.post('/pharmacy/batches', {
        ...batchForm,
        medicine_id: Number(batchForm.medicine_id),
        quantity: Number(batchForm.quantity),
      });
      addToast('Batch received and stocked in.', 'success');
      setBatchModal(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to add batch.', 'error');
    }
  };

  const handleTransaction = async (e) => {
    e.preventDefault();
    try {
      await api.post('/pharmacy/transactions', {
        batch_id: txnModal.id,
        transaction_type: txnForm.transaction_type,
        quantity: Number(txnForm.quantity),
        reference_note: txnForm.reference_note,
      });
      addToast('Stock transaction recorded.', 'success');
      setTxnModal(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Transaction failed.', 'error');
    }
  };

  const handleReconcile = async (e) => {
    e.preventDefault();
    try {
      const { data: res } = await api.post('/pharmacy/reconcile', {
        batch_id: reconcileModal.id,
        physical_quantity: Number(reconcileForm.physical_quantity),
        reason: reconcileForm.reason,
      });
      addToast(res.message, 'success');
      setReconcileModal(null);
      loadData();
    } catch (err) {
      addToast(err, 'error');
    }
  };

  const medColumns = [
    { key: 'medicine_code', label: 'Code', render: (r) => <span className="font-mono font-bold text-navy-900">{r.medicine_code}</span> },
    { key: 'name', label: 'Medicine Name', render: (r) => <span className="font-semibold text-navy-950">{r.name}</span> },
    { key: 'category', label: 'Category' },
    {
      key: 'usable_quantity',
      label: 'Usable Stock',
      render: (r) => (
        <span className={`font-bold ${r.is_low_stock ? 'text-red-600' : 'text-emerald-700'}`}>
          {r.usable_quantity} {r.unit}
        </span>
      ),
    },
    { key: 'reorder_level', label: 'Reorder Level' },
    {
      key: 'batches',
      label: 'Batches & Expiry',
      render: (r) => (
        <div className="space-y-1.5">
          {r.batches.map((b) => (
            <div key={b.id} className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-mono font-semibold">{b.batch_number}</span>
              <span>({b.quantity})</span>
              <span className="text-slate-500">Exp {b.expiry_date}</span>
              <StatusBadge status={b.expiry_status} />
              {canManage && (
                <>
                  <Button
                    variant="primary"
                    size="xs"
                    onClick={() => {
                      setTxnForm({ transaction_type: 'stock_out', quantity: 1, reference_note: '' });
                      setTxnModal({ ...b, medicine_name: r.name });
                    }}
                  >
                    Stock In/Out
                  </Button>
                  <Button
                    variant="outline"
                    size="xs"
                    onClick={() => {
                      setReconcileForm({ physical_quantity: b.quantity, reason: 'Physical shelf count audit' });
                      setReconcileModal({ ...b, medicine_name: r.name });
                    }}
                  >
                    Reconcile
                  </Button>
                </>
              )}
            </div>
          ))}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Pharmacy Medicine Catalogue</h1>
          <p className="text-sm text-slate-500">Manage medicine inventory, supplier batches, low-stock and near-expiry alerts.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="outline" icon={History} onClick={() => navigate('/pharmacy-transactions')}>
            Transaction Ledger
          </Button>
          {canManage && (
            <>
              <Button
                variant="teal"
                icon={ArrowUpDown}
                onClick={() => {
                  setBatchForm({
                    medicine_id: data.medicines[0]?.id || '',
                    batch_number: '',
                    quantity: 50,
                    expiry_date: '',
                    supplier_name: '',
                  });
                  setBatchModal(true);
                }}
              >
                Receive Batch
              </Button>
              <Button variant="primary" icon={Plus} onClick={() => setMedModal(true)}>
                Add Medicine
              </Button>
            </>
          )}
        </div>
      </div>

      {data.alerts.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 space-y-2.5">
          <h3 className="text-sm font-bold text-amber-900 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-600" /> Active Pharmacy Alerts ({data.alerts.length})
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {data.alerts.map((al, i) => (
              <div key={i} className="bg-white rounded-xl border border-amber-200 p-3 flex items-center justify-between text-xs">
                <div>
                  <p className="font-bold text-navy-950">{al.medicine_name}</p>
                  <p className="text-slate-500">Batch {al.batch_number} • Qty: {al.quantity}</p>
                </div>
                <StatusBadge status={al.alert_type} />
              </div>
            ))}
          </div>
        </div>
      )}

      <DataTable columns={medColumns} data={data.medicines} loading={loading} searchPlaceholder="Search medicines..." />

      <Modal isOpen={medModal} onClose={() => setMedModal(false)} title="Add Medicine to Catalogue" size="sm">
        <form onSubmit={handleAddMedicine} className="space-y-4">
          <InputField label="Medicine Name" required value={medForm.name} onChange={(e) => setMedForm({ ...medForm, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Category" required value={medForm.category} onChange={(e) => setMedForm({ ...medForm, category: e.target.value })} />
            <InputField label="Unit" required value={medForm.unit} onChange={(e) => setMedForm({ ...medForm, unit: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Reorder Level" type="number" value={medForm.reorder_level} onChange={(e) => setMedForm({ ...medForm, reorder_level: e.target.value })} />
            <InputField label="Unit Price" type="number" value={medForm.unit_price} onChange={(e) => setMedForm({ ...medForm, unit_price: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setMedModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Save Medicine</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={batchModal} onClose={() => setBatchModal(false)} title="Receive Medicine Batch" size="sm">
        <form onSubmit={handleAddBatch} className="space-y-4">
          <SelectField
            label="Medicine"
            value={batchForm.medicine_id}
            onChange={(e) => setBatchForm({ ...batchForm, medicine_id: e.target.value })}
            options={data.medicines.map((m) => ({ value: m.id, label: m.name }))}
          />
          <InputField label="Batch Number" required value={batchForm.batch_number} onChange={(e) => setBatchForm({ ...batchForm, batch_number: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Quantity" type="number" required value={batchForm.quantity} onChange={(e) => setBatchForm({ ...batchForm, quantity: e.target.value })} />
            <InputField label="Expiry Date" type="date" required value={batchForm.expiry_date} onChange={(e) => setBatchForm({ ...batchForm, expiry_date: e.target.value })} />
          </div>
          <InputField label="Supplier Name" required value={batchForm.supplier_name} onChange={(e) => setBatchForm({ ...batchForm, supplier_name: e.target.value })} />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setBatchModal(false)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Receive Stock</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={Boolean(txnModal)} onClose={() => setTxnModal(null)} title={`Stock Movement — ${txnModal?.medicine_name || ''}`} subtitle={`Batch ${txnModal?.batch_number || ''}`} size="sm">
        <form onSubmit={handleTransaction} className="space-y-4">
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
            <Button variant="outline" size="sm" onClick={() => setTxnModal(null)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Confirm Transaction</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={Boolean(reconcileModal)} onClose={() => setReconcileModal(null)} title={`Reconcile Batch — ${reconcileModal?.batch_number || ''}`} subtitle={reconcileModal?.medicine_name} size="sm">
        <form onSubmit={handleReconcile} className="space-y-4">
          <InputField label="Physical Quantity Counted" type="number" min="0" required value={reconcileForm.physical_quantity} onChange={(e) => setReconcileForm({ ...reconcileForm, physical_quantity: e.target.value })} />
          <InputField label="Reconciliation Reason" required value={reconcileForm.reason} onChange={(e) => setReconcileForm({ ...reconcileForm, reason: e.target.value })} />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setReconcileModal(null)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm">Confirm Reconciliation</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
