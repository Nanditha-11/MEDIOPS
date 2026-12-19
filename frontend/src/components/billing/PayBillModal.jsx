import React, { useEffect, useState } from 'react';
import { QrCode, Banknote, CheckCircle2 } from 'lucide-react';
import api from '../../services/api';
import { useToast } from '../../context/ToastContext';
import Modal from '../common/Modal';
import Button from '../common/Button';
import UpiQrCard from '../common/UpiQrCard';
import { InputField } from '../common/FormFields';

export default function PayBillModal({
  bill,
  isStaff = false,
  onClose,
  onPaymentSuccess,
}) {
  const { addToast } = useToast();

  const [payOption, setPayOption] = useState('partial'); // 'partial' | 'total'
  const [partialAmount, setPartialAmount] = useState('');
  const [paymentMode, setPaymentMode] = useState('UPI');
  const [qrVisible, setQrVisible] = useState(false);
  const [qrAmount, setQrAmount] = useState(0);
  const [txRef, setTxRef] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const totalBill = Number(bill?.total_amount || 0);
  const amountPaid = Number(bill?.amount_paid || 0);
  const balanceDue = Number(bill?.balance_due ?? (bill?.payment_status === 'paid' ? 0 : totalBill));

  useEffect(() => {
    if (!bill) return;
    setPayOption('partial');
    const due = Number(bill.balance_due ?? (bill.payment_status === 'paid' ? 0 : bill.total_amount || 0));
    setPartialAmount(due > 0 ? Math.min(due, Math.round(due / 2) || due).toString() : '');
    setPaymentMode('UPI');
    setQrVisible(false);
    setQrAmount(0);
    setTxRef('');
  }, [bill]);

  if (!bill) return null;

  const selectedAmount = payOption === 'total'
    ? balanceDue
    : Number(partialAmount || 0);

  const isAmountValid = Number.isFinite(selectedAmount) && selectedAmount > 0 && selectedAmount <= balanceDue;
  const remainingAfter = isAmountValid ? Math.max(0, balanceDue - selectedAmount) : balanceDue;

  const handleGenerateQr = () => {
    if (!isAmountValid) {
      addToast(`Enter a valid amount between ₹1 and ₹${balanceDue.toFixed(2)}.`, 'error');
      return;
    }
    setPaymentMode('UPI');
    setQrAmount(selectedAmount);
    setQrVisible(true);
  };

  const handleConfirmPayment = async (e) => {
    e.preventDefault();
    if (!isAmountValid) {
      addToast(`Enter a valid amount between ₹1 and ₹${balanceDue.toFixed(2)}.`, 'error');
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await api.post(`/billing/${bill.id}/pay`, {
        payment_option: payOption,
        amount: selectedAmount,
        payment_mode: paymentMode,
        transaction_reference: txRef.trim() || null,
      });
      addToast(data?.message || `Payment of ₹${selectedAmount.toFixed(2)} recorded.`, 'success');
      onPaymentSuccess?.(data?.bill);
      onClose?.();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Payment failed.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal isOpen={Boolean(bill)} onClose={onClose} title={`Pay Bill — ${bill.bill_number}`} size="md">
      <form onSubmit={handleConfirmPayment} className="space-y-4">
        {/* Clean Summary Strip */}
        <div className="grid grid-cols-3 gap-2.5">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Total Bill</p>
            <p className="text-base font-bold text-navy-950 mt-0.5">₹{totalBill.toFixed(2)}</p>
          </div>
          <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-emerald-700">Paid So Far</p>
            <p className="text-base font-bold text-emerald-700 mt-0.5">₹{amountPaid.toFixed(2)}</p>
          </div>
          <div className="p-3 rounded-xl bg-red-50/70 border border-red-200 text-center">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-red-700">Balance Due</p>
            <p className="text-base font-bold text-red-600 mt-0.5">₹{balanceDue.toFixed(2)}</p>
          </div>
        </div>

        {/* Option Choice: Partial Amount vs Total Amount */}
        <div className="space-y-1.5">
          <span className="block text-xs font-bold text-slate-700">Select Payment Type</span>
          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => {
                setPayOption('partial');
                setQrVisible(false);
              }}
              className={`py-2.5 px-3 rounded-xl border text-xs font-bold transition-colors ${
                payOption === 'partial'
                  ? 'bg-[#0B3A63] text-white border-[#0B3A63]'
                  : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
              }`}
            >
              Pay Partial Amount
            </button>
            <button
              type="button"
              onClick={() => {
                setPayOption('total');
                setQrVisible(false);
              }}
              className={`py-2.5 px-3 rounded-xl border text-xs font-bold transition-colors ${
                payOption === 'total'
                  ? 'bg-[#0B3A63] text-white border-[#0B3A63]'
                  : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
              }`}
            >
              Pay Total Amount (₹{balanceDue.toFixed(2)})
            </button>
          </div>
        </div>

        {/* Amount Entry when Partial */}
        {payOption === 'partial' && (
          <div className="space-y-1.5">
            <InputField
              label={`Enter Amount to Pay (₹) — Max ₹${balanceDue.toFixed(2)}`}
              type="number"
              min="1"
              max={balanceDue}
              step="0.01"
              required
              placeholder="e.g. 2000"
              value={partialAmount}
              onChange={(e) => {
                setPartialAmount(e.target.value);
                setQrVisible(false);
              }}
            />
            {isAmountValid && (
              <p className="text-xs text-slate-600">
                After paying <strong>₹{selectedAmount.toFixed(2)}</strong>, remaining due will be{' '}
                <strong className={remainingAfter > 0 ? 'text-amber-700' : 'text-emerald-700'}>
                  ₹{remainingAfter.toFixed(2)}
                </strong>
                {remainingAfter > 0 ? ' (Partially Paid).' : ' (Fully Paid).'}
              </p>
            )}
          </div>
        )}

        {/* Payment Mode */}
        <div className="space-y-1.5">
          <span className="block text-xs font-bold text-slate-700">Payment Method</span>
          <div className={`grid ${isStaff ? 'grid-cols-2' : 'grid-cols-1'} gap-2.5`}>
            <button
              type="button"
              onClick={() => setPaymentMode('UPI')}
              className={`py-2.5 px-3 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 transition-colors ${
                paymentMode === 'UPI'
                  ? 'bg-teal-600 text-white border-teal-600'
                  : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
              }`}
            >
              <QrCode className="w-4 h-4" /> Pay via UPI QR
            </button>
            {isStaff && (
              <button
                type="button"
                onClick={() => {
                  setPaymentMode('Cash');
                  setQrVisible(false);
                }}
                className={`py-2.5 px-3 rounded-xl border text-xs font-bold flex items-center justify-center gap-2 transition-colors ${
                  paymentMode === 'Cash'
                    ? 'bg-[#0B3A63] text-white border-[#0B3A63]'
                    : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                }`}
              >
                <Banknote className="w-4 h-4" /> Cash
              </button>
            )}
          </div>
        </div>

        {/* Generate QR Code button + Rendered QR for Exact Amount */}
        {paymentMode === 'UPI' && (
          <div className="space-y-3">
            {(!qrVisible || qrAmount !== selectedAmount) ? (
              <Button
                type="button"
                variant="teal"
                size="sm"
                icon={QrCode}
                className="w-full"
                onClick={handleGenerateQr}
              >
                Generate QR Code for ₹{isAmountValid ? selectedAmount.toFixed(2) : '0.00'}
              </Button>
            ) : (
              <UpiQrCard
                amount={qrAmount}
                note={`Hospital Bill ${bill.bill_number}`}
                title={`Scan UPI QR to Pay ₹${qrAmount.toFixed(2)}`}
                compact
              />
            )}
          </div>
        )}

        <InputField
          label={paymentMode === 'UPI' ? 'UPI Reference / UTR (Optional)' : 'Receipt Ref (Optional)'}
          placeholder="e.g. UTR12345678"
          value={txRef}
          onChange={(e) => setTxRef(e.target.value)}
        />

        <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
          <Button type="button" variant="outline" size="sm" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="success" size="sm" icon={CheckCircle2} loading={submitting} disabled={!isAmountValid}>
            Confirm ₹{isAmountValid ? selectedAmount.toFixed(2) : '0.00'} Payment
          </Button>
        </div>
      </form>
    </Modal>
  );
}
