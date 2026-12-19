import React, { useState } from 'react';
import { FlaskConical, Flag, Download } from 'lucide-react';
import api from '../../services/api';
import { usePatientPortal } from '../../hooks/usePatientPortal';
import { useToast } from '../../context/ToastContext';
import { downloadProtectedFile } from '../../utils/download';
import DataTable from '../../components/common/DataTable';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';
import Modal from '../../components/common/Modal';
import { InputField, SelectField, TextareaField } from '../../components/common/FormFields';

export default function PatientPortalTests() {
  const { record, loading, error } = usePatientPortal();
  const { addToast } = useToast();
  const [flagTest, setFlagTest] = useState(null);
  const [flagForm, setFlagForm] = useState({ subject: '', description: '', severity: 'urgent' });
  const [submitting, setSubmitting] = useState(false);

  if (error) return <p className="p-8 text-center text-sm text-red-600">{error}</p>;

  const openFlagModal = (order) => {
    setFlagTest(order);
    setFlagForm({
      subject: `Report Query / Flag: ${order.test_name} (${order.order_code})`,
      description: '',
      severity: 'urgent',
    });
  };

  const handleFlagSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const { data: depts } = await api.get('/system/departments').catch(() => ({ data: [] }));
      const labDept = (depts || []).find(
        (d) => d.code === 'LAB' || /pathology|lab/i.test(d.name || ''),
      );
      const { data } = await api.post('/complaints', {
        department_id: labDept?.id || null,
        subject: flagForm.subject,
        description: flagForm.description,
        severity: flagForm.severity,
      });
      addToast(
        `Report issue logged (${data.complaint_code}) and sent to Administration & Patient Complaints.`,
        'success',
      );
      setFlagTest(null);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Could not flag diagnostic report.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownload = async (r) => {
    try {
      await downloadProtectedFile(
        `/laboratory/results/${r.result_id}/report-file`,
        r.report_file_name || `${r.order_code}.pdf`,
      );
    } catch (err) {
      addToast(err.response?.data?.detail || 'Report file is not released yet.', 'error');
    }
  };

  const columns = [
    { key: 'order_code', label: 'Order #', render: (r) => <span className="font-mono font-bold text-navy-900">{r.order_code}</span> },
    {
      key: 'test_name',
      label: 'Diagnostic Test',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.test_name}</p>
          <p className="text-xs text-slate-500">{r.test_category} • Ordered by {r.ordered_by}</p>
        </div>
      ),
    },
    { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
    {
      key: 'status',
      label: 'Report Status',
      render: (r) => (
        <div className="space-y-1">
          <StatusBadge status={r.status} />
          {r.report_status && r.report_status !== 'pending' && (
            <div>
              <StatusBadge
                status={r.report_status}
                label={r.report_status === 'released' ? 'Released' : 'Doctor Review Pending'}
              />
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'result_summary',
      label: 'Test Result & Report',
      render: (r) =>
        r.result_summary ? (
          <div className="text-xs max-w-md space-y-1">
            <p className="font-semibold text-emerald-800">{r.result_summary}</p>
            {r.findings && <p className="text-slate-600">{r.findings}</p>}
            {r.report_reference && <p className="text-slate-400 font-mono">Ref: {r.report_reference}</p>}
            {r.can_download_report && (
              <Button variant="teal" size="xs" icon={Download} onClick={() => handleDownload(r)}>
                Download Report ({r.report_file_name})
              </Button>
            )}
          </div>
        ) : (
          <span className="text-xs text-slate-400">Awaiting doctor verification &amp; release</span>
        ),
    },
    {
      key: 'actions',
      label: 'Support',
      render: (r) => (
        <Button variant="softAmber" size="xs" icon={Flag} onClick={() => openFlagModal(r)}>
          Flag Report
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2">
          <FlaskConical className="w-6 h-6 text-teal-600" /> Diagnostic &amp; Lab Tests
        </h1>
        <p className="text-sm text-slate-500">View diagnostic tests ordered during your hospital visits and download verified reports once released by your doctor.</p>
      </div>

      <DataTable
        columns={columns}
        data={record?.tests || []}
        loading={loading}
        searchPlaceholder="Search test name or order code..."
        emptyTitle="No diagnostic tests recorded"
        emptyDescription="Tests ordered by your physician will appear here."
      />

      <Modal
        isOpen={Boolean(flagTest)}
        onClose={() => setFlagTest(null)}
        title={`Flag Report Issue — ${flagTest?.order_code || ''}`}
        subtitle="Logs a ticket directly to Hospital Administration & Patient Complaints for resolution."
        size="md"
      >
        <form onSubmit={handleFlagSubmit} className="space-y-4">
          <InputField
            label="Subject"
            required
            value={flagForm.subject}
            onChange={(e) => setFlagForm({ ...flagForm, subject: e.target.value })}
          />
          <SelectField
            label="Urgency"
            value={flagForm.severity}
            onChange={(e) => setFlagForm({ ...flagForm, severity: e.target.value })}
            options={[
              { value: 'normal', label: 'Normal' },
              { value: 'urgent', label: 'Urgent' },
              { value: 'critical', label: 'Critical' },
            ]}
          />
          <TextareaField
            label="Describe the Issue (Delay / Incorrect Details / Query)"
            required
            value={flagForm.description}
            onChange={(e) => setFlagForm({ ...flagForm, description: e.target.value })}
            placeholder="Describe the delay or concern with this diagnostic report..."
          />
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setFlagTest(null)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm" loading={submitting}>Submit Flagged Report</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
