import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Printer, CreditCard, Activity } from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import Button from '../components/common/Button';
import StatusBadge from '../components/common/StatusBadge';
import PayBillModal from '../components/billing/PayBillModal';

function fmtDateTime(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-IN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function BillA4View() {
  const { billId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { addToast } = useToast();

  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [payOpen, setPayOpen] = useState(false);

  const isStaff = [ROLES.ADMIN, ROLES.RECEPTIONIST].includes(user?.role);

  const loadBill = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get(`/billing/${billId}`);
      setDetail(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Unable to load A4 hospital bill.', 'error');
    } finally {
      setLoading(false);
    }
  }, [billId, addToast]);

  useEffect(() => {
    loadBill();
  }, [loadBill]);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-100 flex items-center justify-center text-sm text-slate-600">
        Loading Hospital A4 Bill...
      </div>
    );
  }

  if (!detail?.bill) {
    return (
      <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center gap-3 p-6">
        <p className="text-sm font-semibold text-red-700">Hospital bill not found or access denied.</p>
        <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate(-1)}>
          Back
        </Button>
      </div>
    );
  }

  const { bill, patient, admission } = detail;
  const due = Number(bill.balance_due ?? 0);
  const paid = Number(bill.amount_paid ?? 0);

  return (
    <div className="min-h-screen bg-slate-100 py-8 px-4 print:bg-white print:p-0">
      {/* Screen-only Action Bar */}
      <div className="no-print max-w-[210mm] mx-auto mb-5 flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-xl px-5 py-3 shadow-xs">
        <Button variant="outline" size="sm" icon={ArrowLeft} onClick={() => navigate(-1)}>
          Back to Billing
        </Button>
        <div className="flex items-center gap-2.5">
          {due > 0 && (
            <Button variant="teal" size="sm" icon={CreditCard} onClick={() => setPayOpen(true)}>
              Pay Due (₹{due.toFixed(2)})
            </Button>
          )}
          <Button variant="primary" size="sm" icon={Printer} onClick={() => window.print()}>
            Print A4 Bill
          </Button>
        </div>
      </div>

      {/* Formal A4 Portrait Document (210mm x 297mm) */}
      <article className="max-w-[210mm] min-h-[297mm] mx-auto bg-white text-slate-900 border border-slate-300 shadow-sm p-10 print:border-0 print:shadow-none print:p-2 flex flex-col justify-between">
        <div className="space-y-6">
          {/* Header */}
          <header className="border-b-2 border-[#0B3A63] pb-4 flex items-start justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-lg bg-[#0B3A63] text-white flex items-center justify-center shrink-0">
                <Activity className="w-6 h-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-tight text-[#0B3A63] uppercase">
                  MEDIOPS Hospital
                </h1>
                <p className="text-xs text-slate-600 uppercase tracking-wider font-medium">
                  Hospital Operations &amp; Clinical Billing Receipt
                </p>
              </div>
            </div>

            <div className="text-right space-y-1 text-xs">
              <StatusBadge status={bill.payment_status} />
              <p className="pt-1">
                Bill #: <strong className="font-mono text-[#0B3A63] text-sm">{bill.bill_number}</strong>
              </p>
              <p className="text-slate-600">Bill Date: <strong>{fmtDateTime(bill.created_at)}</strong></p>
            </div>
          </header>

          {/* Document Title */}
          <div className="text-center">
            <h2 className="text-sm font-bold tracking-widest uppercase text-[#0B3A63] border-b border-slate-200 pb-2">
              Hospital Bill / Payment Receipt
            </h2>
          </div>

          {/* 2-Column Patient & Admission Details */}
          <section className="grid grid-cols-2 border border-slate-300 bg-slate-50/40 text-xs">
            <div className="p-4 space-y-1.5 border-r border-slate-300">
              <p className="text-[11px] font-bold uppercase tracking-wider text-[#0B3A63] mb-1">Patient Information</p>
              <p><span className="text-slate-500">Patient Name:</span> <strong>{patient.full_name}</strong></p>
              <p><span className="text-slate-500">Patient ID:</span> <strong className="font-mono">{patient.patient_code}</strong></p>
              <p><span className="text-slate-500">Age / Gender:</span> <strong>{patient.age ?? '—'} Yrs / {patient.gender || '—'}</strong></p>
              <p><span className="text-slate-500">Contact:</span> <strong>{patient.contact_number || '—'}</strong></p>
              {patient.address && <p><span className="text-slate-500">Address:</span> {patient.address}</p>}
            </div>

            <div className="p-4 space-y-1.5">
              <p className="text-[11px] font-bold uppercase tracking-wider text-[#0B3A63] mb-1">Hospital &amp; Admission Info</p>
              <p><span className="text-slate-500">Visit / IP ID:</span> <strong className="font-mono">{admission.visit_code || 'OPD'}</strong></p>
              <p><span className="text-slate-500">Department:</span> <strong>{admission.department || '—'}</strong></p>
              <p><span className="text-slate-500">Treating Doctor:</span> <strong>{admission.treating_doctor || '—'}</strong></p>
              <p><span className="text-slate-500">Ward / Bed:</span> <strong>{admission.room_bed || 'Outpatient'}</strong></p>
              <p>
                <span className="text-slate-500">Insurance:</span>{' '}
                <strong>{bill.insurance_provider || 'Self-Pay'}</strong>
                {bill.insurance_claim_id ? ` (${bill.insurance_claim_id})` : ''}
              </p>
            </div>
          </section>

          {/* Service Line Items Table */}
          <section>
            <table className="w-full text-xs border border-slate-300 border-collapse">
              <thead>
                <tr className="bg-[#0B3A63] text-white">
                  <th className="py-2.5 px-3 text-left w-10 border-r border-slate-600">#</th>
                  <th className="py-2.5 px-3 text-left border-r border-slate-600">Service Description</th>
                  <th className="py-2.5 px-3 text-right w-20 border-r border-slate-600">Qty</th>
                  <th className="py-2.5 px-3 text-right w-28 border-r border-slate-600">Unit Price</th>
                  <th className="py-2.5 px-3 text-right w-32">Amount</th>
                </tr>
              </thead>
              <tbody>
                {(bill.line_items || []).map((it, idx) => (
                  <tr key={idx} className="border-t border-slate-200 print-avoid-break">
                    <td className="py-2.5 px-3 border-r border-slate-200 text-slate-500">{idx + 1}</td>
                    <td className="py-2.5 px-3 border-r border-slate-200 font-medium text-slate-900">{it.description}</td>
                    <td className="py-2.5 px-3 border-r border-slate-200 text-right">{it.quantity}</td>
                    <td className="py-2.5 px-3 border-r border-slate-200 text-right font-mono">₹{Number(it.unit_price).toFixed(2)}</td>
                    <td className="py-2.5 px-3 text-right font-mono font-semibold">₹{Number(it.amount).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* Payments & Dates Paid + Right-Aligned Financial Summary */}
          <section className="grid grid-cols-12 gap-5 items-start print-avoid-break">
            <div className="col-span-7 border border-slate-300">
              <div className="px-3 py-2 bg-slate-100 border-b border-slate-300 text-[11px] font-bold uppercase tracking-wider text-[#0B3A63]">
                Payment History (With Date Paid)
              </div>
              {Array.isArray(bill.payments) && bill.payments.length > 0 ? (
                <table className="w-full text-[11px]">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="py-2 px-2.5 text-left">Date Paid</th>
                      <th className="py-2 px-2 text-left">Status / Mode</th>
                      <th className="py-2 px-2 text-left">Reference</th>
                      <th className="py-2 px-2.5 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {bill.payments.map((p, i) => {
                      const isFinalPayment = due === 0 && i === bill.payments.length - 1;
                      return (
                        <tr key={p.id}>
                          <td className="py-2 px-2.5 font-medium">{fmtDateTime(p.paid_at)}</td>
                          <td className="py-2 px-2">
                            <span className="font-semibold">{p.payment_mode}</span>
                            <span className={`block text-[10px] font-semibold ${isFinalPayment ? 'text-emerald-700' : 'text-amber-700'}`}>
                              {isFinalPayment ? 'Settled' : 'Partially Paid'}
                            </span>
                          </td>
                          <td className="py-2 px-2 font-mono">{p.payment_reference}</td>
                          <td className="py-2 px-2.5 text-right font-mono font-bold text-emerald-700">₹{Number(p.amount).toFixed(2)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              ) : (
                <p className="p-3.5 text-xs text-slate-500">
                  No payments recorded yet. Status: <strong className="uppercase">{bill.payment_status}</strong>
                </p>
              )}
            </div>

            <div className="col-span-5 border border-slate-300 text-xs">
              <div className="px-3 py-2 bg-slate-100 border-b border-slate-300 text-[11px] font-bold uppercase tracking-wider text-[#0B3A63]">
                Bill Summary
              </div>
              <div className="divide-y divide-slate-200">
                <div className="px-3 py-2 flex justify-between">
                  <span className="text-slate-600">Subtotal</span>
                  <span className="font-mono font-semibold">₹{Number(bill.subtotal).toFixed(2)}</span>
                </div>
                <div className="px-3 py-2 flex justify-between">
                  <span className="text-slate-600">Tax</span>
                  <span className="font-mono">₹{Number(bill.tax_amount).toFixed(2)}</span>
                </div>
                <div className="px-3 py-2 flex justify-between">
                  <span className="text-slate-600">Insurance Covered</span>
                  <span className="font-mono">-₹{Number(bill.insurance_covered).toFixed(2)}</span>
                </div>
                <div className="px-3 py-2.5 flex justify-between bg-slate-50 font-bold text-sm text-[#0B3A63]">
                  <span>Total Bill</span>
                  <span className="font-mono">₹{Number(bill.total_amount).toFixed(2)}</span>
                </div>
                <div className="px-3 py-2 flex justify-between text-emerald-700 font-semibold">
                  <span>Amount Paid</span>
                  <span className="font-mono">₹{paid.toFixed(2)}</span>
                </div>
                <div className={`px-3 py-2.5 flex justify-between font-bold text-sm ${due > 0 ? 'text-red-600 bg-red-50/40' : 'text-emerald-700 bg-emerald-50/40'}`}>
                  <span>Balance Due</span>
                  <span className="font-mono">₹{due.toFixed(2)}</span>
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* Clean A4 Footer */}
        <footer className="mt-10 pt-5 border-t border-slate-300 text-xs print-avoid-break">
          <div className="flex items-end justify-between gap-6 pt-4">
            <div>
              <p className="font-bold text-slate-800">Prepared By</p>
              <p className="text-slate-600 mt-1">MEDIOPS Billing Desk</p>
              <p className="text-[11px] text-slate-400 mt-1">Printed: {fmtDateTime(new Date().toISOString())}</p>
            </div>
            <div className="text-right">
              <div className="h-10 border-b border-slate-400 w-52 ml-auto" />
              <p className="font-semibold text-slate-700 mt-1">Authorized Signature &amp; Stamp</p>
            </div>
          </div>
        </footer>
      </article>

      <PayBillModal
        bill={payOpen ? bill : null}
        isStaff={isStaff}
        onClose={() => setPayOpen(false)}
        onPaymentSuccess={() => loadBill()}
      />
    </div>
  );
}
