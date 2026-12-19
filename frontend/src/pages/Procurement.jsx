import React, { useEffect, useState, useCallback } from 'react';
import { ShoppingCart, Plus, CheckCircle2 } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

export default function Procurement() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState({ supplier_name: '', item_category: 'Medicine', item_summary: '', estimated_cost: 0 });

  const canApprove = [ROLES.ADMIN, ROLES.HOSPITAL_MANAGER].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/procurement');
      setOrders(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load procurement orders.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/procurement', { ...form, estimated_cost: Number(form.estimated_cost) });
      addToast('Purchase order submitted.', 'success');
      setModalOpen(false);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to create purchase order.', 'error');
    }
  };

  const updateStatus = async (id, status) => {
    try {
      await api.patch(`/procurement/${id}`, { status });
      addToast(`PO marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Update failed.', 'error');
    }
  };

  const columns = [
    { key: 'po_number', label: 'PO #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.po_number}</span> },
    { key: 'supplier_name', label: 'Supplier', nowrap: true },
    { key: 'item_category', label: 'Category', nowrap: true },
    { key: 'item_summary', label: 'Items Ordered' },
    { key: 'estimated_cost', label: 'Est. Cost', nowrap: true, render: (r) => `₹${r.estimated_cost.toFixed(2)}` },
    { key: 'status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'actions',
      label: 'Action',
      nowrap: true,
      render: (r) =>
        canApprove && r.status !== 'received' ? (
          <Button
            variant="success"
            size="xs"
            icon={CheckCircle2}
            onClick={() => updateStatus(r.id, r.status === 'requested' ? 'approved' : 'received')}
          >
            {r.status === 'requested' ? 'Approve PO' : 'Mark Received'}
          </Button>
        ) : (
          <span className="text-xs text-slate-400">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
            <ShoppingCart className="w-6 h-6 text-teal-600" /> Procurement & Vendors
          </h1>
          <p className="text-sm text-slate-500">Manage pharmacy, consumable, and medical equipment purchase requests.</p>
        </div>
        <Button variant="primary" icon={Plus} onClick={() => setModalOpen(true)}>
          New Purchase Order
        </Button>
      </div>

      <DataTable columns={columns} data={orders} loading={loading} searchPlaceholder="Search PO #, supplier, or items..." />

      <Modal isOpen={modalOpen} onClose={() => setModalOpen(false)} title="Create Purchase Order" size="md">
        <form onSubmit={handleCreate} className="space-y-4">
          <InputField label="Supplier Name" required value={form.supplier_name} onChange={(e) => setForm({ ...form, supplier_name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <SelectField
              label="Category"
              value={form.item_category}
              onChange={(e) => setForm({ ...form, item_category: e.target.value })}
              options={[
                { value: 'Medicine', label: 'Medicine' },
                { value: 'Equipment', label: 'Equipment' },
                { value: 'Consumables', label: 'Consumables' },
              ]}
            />
            <InputField label="Estimated Cost (₹)" type="number" value={form.estimated_cost} onChange={(e) => setForm({ ...form, estimated_cost: e.target.value })} />
          </div>
          <TextareaField label="Item Summary" required value={form.item_summary} onChange={(e) => setForm({ ...form, item_summary: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Create PO</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
