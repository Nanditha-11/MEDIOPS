import React, { useEffect, useState, useCallback } from 'react';
import {
  Plus, FileCheck, Clock, Play, UserCheck, ShieldCheck,
  Upload, Download, Send, FileText,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ROLES } from '../utils/roles';
import { formatApiError } from '../utils/errors';
import { downloadProtectedFile } from '../utils/download';
import DataTable from '../components/common/DataTable';
import StatusBadge from '../components/common/StatusBadge';
import Modal from '../components/common/Modal';
import Button from '../components/common/Button';
import { InputField, SelectField, TextareaField } from '../components/common/FormFields';

const REPORT_STATUS_LABELS = {
  pending: 'Pending',
  report_uploaded: 'Report Uploaded',
  under_doctor_review: 'Under Doctor Review',
  verified: 'Verified',
  released: 'Released',
};

export default function Laboratory() {
  const { user } = useAuth();
  const { addToast } = useToast();

  const [orders, setOrders] = useState([]);
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [labStaff, setLabStaff] = useState([]);
  const [equipmentList, setEquipmentList] = useState([]);
  const [loading, setLoading] = useState(true);

  const [createModal, setCreateModal] = useState(false);
  const [form, setForm] = useState({
    patient_id: '',
    ordered_by_doctor_id: '',
    assigned_technician_id: '',
    test_name: '',
    test_category: 'Biochemistry',
    priority: 'normal',
    notes: '',
  });

  const [uploadModal, setUploadModal] = useState(null);
  const [uploadForm, setUploadForm] = useState({
    file: null,
    result_summary: '',
    findings: '',
    report_reference: '',
  });
  const [uploading, setUploading] = useState(false);

  const [resultModal, setResultModal] = useState(null);
  const [resForm, setResForm] = useState({ result_summary: '', findings: '', report_reference: '' });
  const [assignModal, setAssignModal] = useState(null);
  const [assignForm, setAssignForm] = useState({ technician_id: '', equipment_id: '', scheduled_slot: '' });

  const canOrder = [ROLES.ADMIN, ROLES.DOCTOR, ROLES.NURSE, ROLES.LAB_STAFF].includes(user?.role);
  const canProcess = [ROLES.ADMIN, ROLES.LAB_STAFF].includes(user?.role);
  const isDoctor = user?.role === ROLES.DOCTOR;

  const fetchEligibleLabStaff = useCallback(async (category = '') => {
    try {
      const { data } = await api.get('/laboratory/eligible-staff', {
        params: category ? { category } : {},
      });
      setLabStaff(data || []);
      return data || [];
    } catch {
      return [];
    }
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [oRes, pRes, dRes, sRes, eqRes] = await Promise.all([
        api.get('/laboratory'),
        api.get('/patients').catch(() => ({ data: [] })),
        api.get('/doctors').catch(() => ({ data: [] })),
        api.get('/laboratory/eligible-staff').catch(() => ({ data: [] })),
        api.get('/equipment').catch(() => ({ data: { equipment: [] } })),
      ]);
      setOrders(oRes.data);
      setPatients(pRes.data);
      setDoctors(dRes.data);
      setLabStaff(sRes.data || []);
      setEquipmentList(eqRes.data?.equipment || []);
    } catch (err) {
      addToast(formatApiError(err, 'Failed to load diagnostic orders.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateOrder = async (e) => {
    e.preventDefault();
    try {
      await api.post('/laboratory', {
        ...form,
        patient_id: Number(form.patient_id),
        ordered_by_doctor_id: form.ordered_by_doctor_id ? Number(form.ordered_by_doctor_id) : null,
        assigned_technician_id: form.assigned_technician_id ? Number(form.assigned_technician_id) : null,
      });
      addToast('Diagnostic order created.', 'success');
      setCreateModal(false);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not create diagnostic order.'), 'error');
    }
  };

  const handleStatusChange = async (id, status) => {
    try {
      const { data } = await api.patch(`/laboratory/${id}/status`, { status });
      addToast(data?.message || `Lab order marked ${status}.`, 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Status update failed.'), 'error');
    }
  };

  const handleUploadReport = async (e) => {
    e.preventDefault();
    if (!uploadForm.file) {
      addToast('Please select a PDF, JPG, or PNG diagnostic report file.', 'error');
      return;
    }
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append('file', uploadForm.file);
      if (uploadForm.result_summary.trim()) fd.append('result_summary', uploadForm.result_summary.trim());
      if (uploadForm.findings.trim()) fd.append('findings', uploadForm.findings.trim());
      if (uploadForm.report_reference.trim()) fd.append('report_reference', uploadForm.report_reference.trim());
      const { data } = await api.post(`/laboratory/${uploadModal.id}/upload-report`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      addToast(data?.message || 'Report uploaded and doctor notified.', 'success');
      setUploadModal(null);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Could not upload diagnostic report.'), 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleRecordResult = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/laboratory/${resultModal.id}/results`, resForm);
      addToast('Diagnostic result recorded & doctors notified.', 'success');
      setResultModal(null);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Failed to record result.'), 'error');
    }
  };

  const handleAssignResources = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/laboratory/${assignModal.id}/assign`, {
        technician_id: Number(assignForm.technician_id),
        equipment_id: assignForm.equipment_id ? Number(assignForm.equipment_id) : null,
        scheduled_slot: assignForm.scheduled_slot || null,
      });
      addToast('Laboratory staff & equipment scheduled for lab order.', 'success');
      setAssignModal(null);
      loadData();
    } catch (err) {
      addToast(formatApiError(err, 'Assignment failed.'), 'error');
    }
  };

  const handleResultAction = async (resultId, action, successMsg) => {
    try {
      await api.post(`/laboratory/results/${resultId}/${action}`);
      addToast(successMsg, 'success');
      loadData();
    } catch (err) {
      addToast(formatApiError(err, `Failed to ${action} report.`), 'error');
    }
  };

  const handleSecureDownload = async (result) => {
    try {
      await downloadProtectedFile(
        `/laboratory/results/${result.id}/report-file`,
        result.report_file_name || 'diagnostic-report.pdf',
      );
    } catch (err) {
      addToast(formatApiError(err, 'Unable to download diagnostic report.'), 'error');
    }
  };

  const columns = [
    { key: 'order_code', label: 'Order #', render: (r) => <span className="font-mono font-bold text-navy-900">{r.order_code}</span> },
    {
      key: 'patient_name',
      label: 'Patient',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.patient_name}</p>
          <p className="text-[11px] text-slate-500 font-mono">
            {r.patient_code} {r.visit_id ? `• Visit #${r.visit_id}` : ''}
          </p>
        </div>
      ),
    },
    {
      key: 'test_name',
      label: 'Test & Lab Staff',
      render: (r) => (
        <div>
          <p className="font-semibold text-navy-950">{r.test_name}</p>
          <p className="text-xs text-slate-500">{r.test_category} • {r.doctor_name}</p>
          {(r.assigned_technician_name || r.equipment_name) && (
            <p className="text-[11px] text-teal-700 font-medium">
              Lab Staff: {r.assigned_technician_name || 'Unassigned'}
              {r.equipment_name ? ` • Eq: ${r.equipment_name}` : ''}
            </p>
          )}
        </div>
      ),
    },
    { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
    {
      key: 'status',
      label: 'Order & Report Status',
      render: (r) => {
        const repSt = r.result?.report_status || 'pending';
        return (
          <div className="space-y-1">
            <StatusBadge status={r.status} />
            <div>
              <StatusBadge status={repSt} label={REPORT_STATUS_LABELS[repSt] || repSt} />
            </div>
          </div>
        );
      },
    },
    {
      key: 'result',
      label: 'Report / Uploaded File',
      render: (r) =>
        r.result ? (
          <div className="text-xs max-w-xs space-y-1">
            <p className="font-semibold text-emerald-800">{r.result.result_summary}</p>
            {r.result.report_file_name && (
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="inline-flex items-center gap-1 text-[11px] font-mono bg-slate-100 px-2 py-0.5 rounded-md text-slate-700">
                  <FileText className="w-3 h-3 text-teal-600" /> {r.result.report_file_name}
                </span>
                <Button variant="outline" size="xs" icon={Download} onClick={() => handleSecureDownload(r.result)}>
                  View File
                </Button>
              </div>
            )}
            <p className="text-[11px] text-slate-500">
              {r.result.uploaded_by_name ? `Uploaded by ${r.result.uploaded_by_name}` : `Ref: ${r.result.report_reference}`}
              {r.result.released_by_name
                ? ` • Released by ${r.result.released_by_name}`
                : r.result.verified_by_name
                ? ` • Verified by ${r.result.verified_by_name}`
                : ''}
            </p>
          </div>
        ) : (
          <span className="text-xs text-slate-400">Pending upload</span>
        ),
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (r) => {
        const repStatus = r.result?.report_status || 'pending';
        return (
          <div className="flex flex-wrap items-center gap-1.5">
            {(canProcess || isDoctor) && r.status !== 'completed' && (
              <Button
                variant="outline"
                size="xs"
                icon={UserCheck}
                onClick={async () => {
                  const list = await fetchEligibleLabStaff(r.test_category);
                  setAssignForm({
                    technician_id: r.assigned_technician_id || list[0]?.id || '',
                    equipment_id: r.equipment_id || equipmentList.find((eq) => eq.status === 'operational')?.id || '',
                    scheduled_slot: '',
                  });
                  setAssignModal(r);
                }}
              >
                Assign Lab Staff
              </Button>
            )}
            {canProcess && repStatus !== 'released' && (
              <Button
                variant="teal"
                size="xs"
                icon={Upload}
                onClick={() => {
                  setUploadForm({
                    file: null,
                    result_summary: r.result?.result_summary || '',
                    findings: r.result?.findings || '',
                    report_reference: r.result?.report_reference || `REP-${r.order_code}`,
                  });
                  setUploadModal(r);
                }}
              >
                {r.result?.report_file_name ? 'Replace Report' : 'Upload Report'}
              </Button>
            )}
            {canProcess && r.status === 'pending' && (
              <Button variant="soft" size="xs" icon={Play} onClick={() => handleStatusChange(r.id, 'processing')}>
                Process
              </Button>
            )}
            {canProcess && r.status !== 'completed' && (
              <Button variant="softAmber" size="xs" icon={Clock} onClick={() => handleStatusChange(r.id, 'delayed')}>
                Flag Delay
              </Button>
            )}
            {canProcess && !r.result && (
              <Button
                variant="success"
                size="xs"
                icon={FileCheck}
                onClick={() => {
                  setResForm({ result_summary: '', findings: '', report_reference: `REP-${r.order_code}` });
                  setResultModal(r);
                }}
              >
                Record Summary
              </Button>
            )}
            {isDoctor && r.result && repStatus === 'report_uploaded' && (
              <Button
                variant="soft"
                size="xs"
                onClick={() => handleResultAction(r.result.id, 'review', 'Report marked Under Doctor Review.')}
              >
                Review
              </Button>
            )}
            {(isDoctor || user?.role === ROLES.ADMIN) && r.result && !r.result.verified_by_name && repStatus !== 'released' && (
              <Button
                variant="outline"
                size="xs"
                icon={ShieldCheck}
                onClick={() => handleResultAction(r.result.id, 'verify', 'Diagnostic report verified.')}
              >
                Verify
              </Button>
            )}
            {isDoctor && r.result && repStatus !== 'released' && (
              <Button
                variant="success"
                size="xs"
                icon={Send}
                onClick={() => handleResultAction(r.result.id, 'release', 'Report released to patient portal & patient notified.')}
              >
                Release to Patient
              </Button>
            )}
          </div>
        );
      },
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Laboratory Coordination &amp; Reports</h1>
          <p className="text-sm text-slate-500">
            Assign laboratory personnel, upload PDF/JPG/PNG diagnostic reports, and manage doctor verification &amp; patient release.
          </p>
        </div>
        {canOrder && (
          <Button
            variant="primary"
            icon={Plus}
            onClick={async () => {
              const list = await fetchEligibleLabStaff('Biochemistry');
              setForm({
                patient_id: patients[0]?.id || '',
                ordered_by_doctor_id: doctors[0]?.id || '',
                assigned_technician_id: list[0]?.id || '',
                test_name: '',
                test_category: 'Biochemistry',
                priority: 'normal',
                notes: '',
              });
              setCreateModal(true);
            }}
          >
            New Diagnostic Request
          </Button>
        )}
      </div>

      <DataTable columns={columns} data={orders} loading={loading} searchPlaceholder="Search patient, order, or lab staff..." />

      <Modal isOpen={createModal} onClose={() => setCreateModal(false)} title="Create Diagnostic Request" size="md">
        <form onSubmit={handleCreateOrder} className="space-y-4">
          <SelectField
            label="Patient"
            required
            value={form.patient_id}
            onChange={(e) => setForm({ ...form, patient_id: e.target.value })}
            options={patients.map((p) => ({ value: p.id, label: `${p.full_name} (${p.patient_code})` }))}
          />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <SelectField
              label="Requesting Doctor"
              value={form.ordered_by_doctor_id}
              onChange={(e) => setForm({ ...form, ordered_by_doctor_id: e.target.value })}
              options={doctors.map((d) => ({ value: d.id, label: d.full_name }))}
            />
            <SelectField
              label="Assign Laboratory Staff"
              value={form.assigned_technician_id}
              onChange={(e) => setForm({ ...form, assigned_technician_id: e.target.value })}
              options={[
                { value: '', label: 'Unassigned (Lab Queue)' },
                ...labStaff.map((s) => ({
                  value: s.id,
                  label: `${s.full_name} (${s.staff_code}) — ${s.effective_label}`,
                })),
              ]}
            />
          </div>
          <InputField
            label="Requested Test Name"
            required
            value={form.test_name}
            onChange={(e) => setForm({ ...form, test_name: e.target.value })}
            placeholder="Complete Blood Count, Chest X-Ray..."
          />
          <div className="grid grid-cols-2 gap-3">
            <SelectField
              label="Category"
              value={form.test_category}
              onChange={async (e) => {
                const cat = e.target.value;
                setForm({ ...form, test_category: cat, assigned_technician_id: '' });
                await fetchEligibleLabStaff(cat);
              }}
              options={[
                { value: 'Biochemistry', label: 'Biochemistry' },
                { value: 'Hematology', label: 'Hematology' },
                { value: 'Radiology', label: 'Radiology' },
                { value: 'Microbiology', label: 'Microbiology' },
              ]}
            />
            <SelectField
              label="Priority"
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value })}
              options={[
                { value: 'normal', label: 'Normal' },
                { value: 'urgent', label: 'Urgent' },
                { value: 'emergency', label: 'Emergency' },
              ]}
            />
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setCreateModal(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Submit Order</Button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(uploadModal)}
        onClose={() => setUploadModal(null)}
        title={`Upload Diagnostic Report — ${uploadModal?.order_code || ''}`}
        subtitle={`Patient: ${uploadModal?.patient_name || ''} (${uploadModal?.patient_code || ''}) • Test: ${uploadModal?.test_name || ''}`}
        size="md"
      >
        <form onSubmit={handleUploadReport} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1.5">
              Diagnostic Report File (PDF, JPG, or PNG — Max 10 MB) <span className="text-red-500">*</span>
            </label>
            <input
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              required
              onChange={(e) => setUploadForm({ ...uploadForm, file: e.target.files?.[0] || null })}
              className="w-full text-xs text-slate-700 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100 border border-slate-300 rounded-xl p-1.5 bg-white"
            />
          </div>
          <InputField
            label="Result Summary"
            value={uploadForm.result_summary}
            onChange={(e) => setUploadForm({ ...uploadForm, result_summary: e.target.value })}
            placeholder="Brief diagnostic summary..."
          />
          <TextareaField
            label="Clinical Findings / Lab Notes"
            value={uploadForm.findings}
            onChange={(e) => setUploadForm({ ...uploadForm, findings: e.target.value })}
          />
          <InputField
            label="Report Reference ID"
            value={uploadForm.report_reference}
            onChange={(e) => setUploadForm({ ...uploadForm, report_reference: e.target.value })}
          />
          <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            Uploading notifies the attending Doctor for verification. The patient will only be notified once the Doctor authorizes release.
          </div>
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setUploadModal(null)}>Cancel</Button>
            <Button type="submit" variant="teal" size="sm" icon={Upload} loading={uploading}>Upload Report</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={Boolean(resultModal)} onClose={() => setResultModal(null)} title={`Record Report — ${resultModal?.order_code || ''}`} size="md">
        <form onSubmit={handleRecordResult} className="space-y-4">
          <TextareaField
            label="Result Summary"
            required
            value={resForm.result_summary}
            onChange={(e) => setResForm({ ...resForm, result_summary: e.target.value })}
            placeholder="Key values and summary..."
          />
          <TextareaField
            label="Detailed Findings"
            value={resForm.findings}
            onChange={(e) => setResForm({ ...resForm, findings: e.target.value })}
          />
          <InputField
            label="Report Reference ID"
            value={resForm.report_reference}
            onChange={(e) => setResForm({ ...resForm, report_reference: e.target.value })}
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setResultModal(null)}>Cancel</Button>
            <Button type="submit" variant="success" size="sm">Save &amp; Complete</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={Boolean(assignModal)} onClose={() => setAssignModal(null)} title={`Assign Laboratory Staff — ${assignModal?.order_code || ''}`} size="sm">
        <form onSubmit={handleAssignResources} className="space-y-4">
          <SelectField
            label="Assign Laboratory Staff"
            required
            value={assignForm.technician_id}
            onChange={(e) => setAssignForm({ ...assignForm, technician_id: e.target.value })}
            options={labStaff.map((s) => ({
              value: s.id,
              label: `${s.full_name} (${s.staff_code}) — ${s.effective_label}`,
            }))}
          />
          <SelectField
            label="Diagnostic Equipment"
            value={assignForm.equipment_id}
            onChange={(e) => setAssignForm({ ...assignForm, equipment_id: e.target.value })}
            options={[
              { value: '', label: 'None / Manual Bench' },
              ...equipmentList.map((eq) => ({ value: eq.id, label: `${eq.name} (${eq.status})` })),
            ]}
          />
          <InputField
            label="Scheduled Slot (Optional)"
            type="datetime-local"
            value={assignForm.scheduled_slot}
            onChange={(e) => setAssignForm({ ...assignForm, scheduled_slot: e.target.value })}
          />
          <div className="flex justify-end gap-2.5 pt-2 border-t border-slate-100">
            <Button variant="outline" size="sm" onClick={() => setAssignModal(null)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm">Assign &amp; Schedule</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
