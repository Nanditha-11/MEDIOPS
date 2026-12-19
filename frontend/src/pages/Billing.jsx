import React, { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, CreditCard, FileText } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import PayBillModal from '../components/billing/PayBillModal';
import { InputField, SelectField } from '../components/common/FormFields';

export default function Billing() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [bills, setBills] = useState([]);
  const [patients, setPatients] = useState([]);
  const [loading, setLoading] = useState(true);

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    patient_id: '',
    tax_rate_percent: 5,
    insurance_covered: 0,
    insurance_provider: '',
    insurance_claim_id: '',
    line_items: [{ description: 'Consultation & Hospital Charges', quantity: 1, unit_price: 800 }],
  });
  const [payBillTarget, setPayBillTarget] = useState(null);

  const canCreate = [ROLES.ADMIN, ROLES.RECEPTIONIST].includes(user?.role);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [bRes, pRes] = await Promise.all([
        api.get('/billing'),
        api.get('/patients').catch(() => ({ data: [] })),
      ]);
      setBills(bRes.data);
      setPatients(pRes.data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load billing records.', 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const addLineItem = () => {
    setForm((f) => ({
      ...f,
      line_items: [...f.line_items, { description: '', quantity: 1, unit_price: 0 }],
    }));
  };

  const removeLineItem = (idx) => {
    setForm((f) => ({
      ...f,
      line_items: f.line_items.filter((_, i) => i !== idx),
    }));
  };

  const updateLineItem = (idx, key, val) => {
    setForm((f) => ({
      ...f,
      line_items: f.line_items.map((item, i) => (i === idx ? { ...item, [key]: val } : item)),
    }));
  };

  const subtotalPreview = form.line_items.reduce((s, it) => s + Number(it.quantity || 0) * Number(it.unit_price || 0), 0);
  const taxPreview = subtotalPreview * (Number(form.tax_rate_percent || 0) / 100);
  const netPreview = Math.max(0, subtotalPreview + taxPreview - Number(form.insurance_covered || 0));

  const handleCreateBill = async (e) => {
    e.preventDefault();
    try {
      await api.post('/billing', {
        patient_id: Number(form.patient_id),
        tax_rate_percent: Number(form.tax_rate_percent),
        insurance_covered: Number(form.insurance_covered),
        insurance_provider: form.insurance_provider || null,
        insurance_claim_id: form.insurance_claim_id || null,
        line_items: form.line_items.map((it) => ({
          description: it.description,
          quantity: Number(it.quantity),
          unit_price: Number(it.unit_price),
        })),
      });
      addToast('Bill generated successfully.', 'success');
      setCreateOpen(false);
      await loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to generate bill.', 'error');
    }
  };

  const columns = [
    { key: 'bill_number', label: 'Bill #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.bill_number}</span> },
    {
      key: 'patient_name',
      label: 'Patient',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.patient_name}</p>
          <p className="text-xs text-slate-500">{r.patient_code}</p>
        </div>
      ),
    },
    { key: 'total_amount', label: 'Total Bill', nowrap: true, render: (r) => <span className="font-semibold text-navy-950">₹{Number(r.total_amount).toFixed(2)}</span> },
    { key: 'amount_paid', label: 'Amount Paid', nowrap: true, render: (r) => <span className="text-emerald-700 font-semibold">₹{Number(r.amount_paid || 0).toFixed(2)}</span> },
    {
      key: 'balance_due',
      label: 'Due',
      nowrap: true,
      render: (r) => {
        const due = Number(r.balance_due ?? (r.payment_status === 'paid' ? 0 : r.total_amount));
        return (
          <span className={`font-bold ${due > 0 ? 'text-red-600' : 'text-emerald-700'}`}>
            ₹{due.toFixed(2)}
          </span>
        );
      },
    },
    { key: 'payment_status', label: 'Status', nowrap: true, render: (r) => <StatusBadge status={r.payment_status} /> },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => {
        const due = Number(r.balance_due ?? (r.payment_status === 'paid' ? 0 : r.total_amount));
        return (
          <div className="flex items-center gap-2">
            {canCreate && due > 0 && (
              <Button variant="teal" size="xs" icon={CreditCard} onClick={() => setPayBillTarget(r)}>
                Pay
              </Button>
            )}
            <Button variant="outline" size="xs" icon={FileText} onClick={() => navigate(`/billing/${r.id}/bill`)}>
              Bill (A4)
            </Button>
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Billing &amp; Insurance</h1>
          <p className="text-sm text-slate-500">
            Generate bills, collect partial or full payments via UPI QR / Cash, and print A4 hospital receipts.
          </p>
        </div>
        {canCreate && (
          <Button
            variant="primary"
            icon={Plus}
            onClick={() => {
              setForm((f) => ({ ...f, patient_id: patients[0]?.id || '' }));
              setCreateOpen(true);
            }}
          >
            Generate Bill
          </Button>
        )}
      </div>

      <DataTable columns={columns} data={bills} loading={loading} searchPlaceholder="Search bills or patients..." />

      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="Generate Patient Bill" size="lg">
        <form onSubmit={handleCreateBill} className="space-y-4">
          <SelectField
            label="Patient"
            required
            value={form.patient_id}
            onChange={(e) => setForm({ ...form, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-700">Service Charges</span>
              <Button variant="soft" size="xs" icon={Plus} onClick={addLineItem}>
                Add Line Item
              </Button>
            </div>
            {form.line_items.map((item, idx) => (
              <div key={idx} className="grid grid-cols-12 gap-2 items-end">
                <div className="col-span-6">
                  <InputField
                    placeholder="Service description"
                    required
                    value={item.description}
                    onChange={(e) => updateLineItem(idx, 'description', e.target.value)}
                  />
                </div>
                <div className="col-span-2">
                  <InputField
                    type="number"
                    min="1"
                    required
                    value={item.quantity}
                    onChange={(e) => updateLineItem(idx, 'quantity', e.target.value)}
                  />
                </div>
                <div className="col-span-3">
                  <InputField
                    type="number"
                    min="0"
                    required
                    value={item.unit_price}
                    onChange={(e) => updateLineItem(idx, 'unit_price', e.target.value)}
                  />
                </div>
                <div className="col-span-1">
                  {form.line_items.length > 1 && (
                    <Button variant="softDanger" size="xs" icon={Trash2} onClick={() => removeLineItem(idx)} />
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <InputField label="Tax Rate (%)" type="number" value={form.tax_rate_percent} onChange={(e) => setForm({ ...form, tax_rate_percent: e.target.value })} />
            <InputField label="Insurance Covered (₹)" type="number" value={form.insurance_covered} onChange={(e) => setForm({ ...form, insurance_covered: e.target.value })} />
            <InputField label="Insurance Provider" value={form.insurance_provider} onChange={(e) => setForm({ ...form, insurance_provider: e.target.value })} />
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between text-sm">
            <span className="text-slate-600">Subtotal: ₹{subtotalPreview.toFixed(2)} + Tax: ₹{taxPreview.toFixed(2)}</span>
            <span className="font-bold text-navy-950">Total Bill: ₹{netPreview.toFixed(2)}</span>
          </div>

          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Generate Bill</Button>
          </div>
        </form>
      </Modal>

      <PayBillModal
        bill={payBillTarget}
        isStaff={canCreate}
        onClose={() => setPayBillTarget(null)}
        onPaymentSuccess={(updated) => {
          if (updated) {
            setBills((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
          } else {
            loadData();
          }
        }}
      />
    </div>
  );
}
