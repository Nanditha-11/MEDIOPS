import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Receipt, CreditCard, FileText } from 'lucide-react';
import { usePatientPortal } from '../../hooks/usePatientPortal';
import DataTable from '../../components/common/DataTable';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';
import PayBillModal from '../../components/billing/PayBillModal';

export default function PatientPortalBills() {
  const { record, loading, error, refresh } = usePatientPortal();
  const navigate = useNavigate();
  const [payBillTarget, setPayBillTarget] = useState(null);

  if (error) return <p className="p-8 text-center text-sm text-red-600">{error}</p>;

  const columns = [
    { key: 'bill_number', label: 'Bill #', nowrap: true, render: (r) => <span className="font-mono font-bold text-navy-900">{r.bill_number}</span> },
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
            {due > 0 && (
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
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <Receipt className="w-6 h-6 text-teal-600" /> Hospital Bills &amp; Insurance
        </h1>
        <p className="text-sm text-slate-500">
          Pay partial or full bill amounts via UPI QR and view or print your A4 hospital receipt.
        </p>
      </div>

      <DataTable
        columns={columns}
        data={record?.bills || []}
        loading={loading}
        searchPlaceholder="Search bill number or insurance..."
        emptyTitle="No bills generated yet"
        emptyDescription="Hospital bills and payment records will appear here."
      />

      <PayBillModal
        bill={payBillTarget}
        isStaff={false}
        onClose={() => setPayBillTarget(null)}
        onPaymentSuccess={() => refresh?.()}
      />
    </div>
  );
}
