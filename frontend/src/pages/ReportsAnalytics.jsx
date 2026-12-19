import React, { useEffect, useState, useCallback } from 'react';
import { BarChart3, Download, Filter, RotateCcw } from 'lucide-react';
import api from '../services/api';
import { useToast } from '../context/ToastContext';
import StatCard from '../components/common/StatCard';
import Button from '../components/common/Button';
import { BarChartCard, DonutChartCard } from '../components/charts/Charts';

export default function ReportsAnalytics() {
  const { addToast } = useToast();
  const [report, setReport] = useState(null);
  const [departmentId, setDepartmentId] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [loading, setLoading] = useState(true);

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/reports/summary', {
        params: {
          department_id: departmentId || undefined,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        },
      });
      setReport(data);
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to load analytics.', 'error');
    } finally {
      setLoading(false);
    }
  }, [departmentId, startDate, endDate, addToast]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const downloadCsv = async (type) => {
    try {
      const res = await api.get(`/reports/export/${type}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `mediops_${type}_report.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      addToast(`Downloaded ${type} CSV report.`, 'success');
    } catch {
      addToast('CSV download failed.', 'error');
    }
  };

  if (loading && !report) {
    return <p className="p-10 text-center text-sm text-slate-500">Generating analytics report...</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950">Reports & Analytics</h1>
          <p className="text-sm text-slate-500">
            Cross-module operational metrics with date/department filters and CSV exports.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {['patients', 'beds', 'pharmacy', 'billing'].map((type) => (
            <Button
              key={type}
              variant="outline"
              size="sm"
              icon={Download}
              onClick={() => downloadCsv(type)}
              className="capitalize"
            >
              {type} CSV
            </Button>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-xs flex flex-wrap items-end gap-4">
        <div className="flex items-center gap-2 text-xs font-bold text-navy-900 pb-2">
          <Filter className="w-4 h-4 text-teal-600" /> Filters:
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-500 mb-1">Department</label>
          <select
            value={departmentId}
            onChange={(e) => setDepartmentId(e.target.value)}
            className="text-sm border border-slate-300 rounded-xl px-3 py-2 bg-white"
          >
            <option value="">All Departments</option>
            {(report?.departments || []).map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-500 mb-1">Start Date</label>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="text-sm border border-slate-300 rounded-xl px-3 py-2" />
        </div>
        <div>
          <label className="block text-[11px] font-bold text-slate-500 mb-1">End Date</label>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="text-sm border border-slate-300 rounded-xl px-3 py-2" />
        </div>
        <Button
          variant="outline"
          size="sm"
          icon={RotateCcw}
          onClick={() => {
            setDepartmentId('');
            setStartDate('');
            setEndDate('');
          }}
        >
          Reset Filters
        </Button>
      </div>

      {report && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard title="Patient Registrations" value={report.patient_registrations.total} subtitle="Filtered active records" tone="navy" icon={BarChart3} />
            <StatCard title="Bed Occupancy Rate" value={`${report.bed_occupancy.occupancy_rate_percent}%`} subtitle={`${report.bed_occupancy.occupied}/${report.bed_occupancy.total} occupied`} tone="teal" />
            <StatCard title="Total Billed (Net)" value={`₹${report.billing.total_billed.toFixed(0)}`} subtitle={`Insurance: ₹${report.billing.insurance_covered.toFixed(0)}`} tone="green" />
            <StatCard title="Pharmacy Low Stock" value={report.pharmacy_inventory.low_stock_count} subtitle={`Out of ${report.pharmacy_inventory.total_medicines} medicines`} tone="amber" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <DonutChartCard
              title="Bed Capacity Report"
              subtitle="Current ward distribution"
              segments={[
                { label: 'Occupied', value: report.bed_occupancy.occupied, color: '#0f2942' },
                { label: 'Available', value: report.bed_occupancy.available, color: '#0d9488' },
                { label: 'Maintenance', value: report.bed_occupancy.maintenance, color: '#d97706' },
              ]}
            />
            <BarChartCard
              title="Diagnostic Request Report"
              subtitle="Status across filtered period"
              data={[
                { label: 'Pending', value: report.diagnostics.pending },
                { label: 'Processing', value: report.diagnostics.processing },
                { label: 'Completed', value: report.diagnostics.completed },
                { label: 'Delayed', value: report.diagnostics.delayed },
              ]}
            />
            <BarChartCard
              title="Doctor & Staff Availability"
              subtitle="Active roster capacity"
              barColor="#0d9488"
              data={[
                { label: 'Doctors Available', value: report.doctor_availability.available },
                { label: 'Doctors Busy', value: report.doctor_availability.busy },
                { label: 'Staff On Duty', value: report.staff_availability.on_duty },
                { label: 'Staff Off Duty', value: report.staff_availability.off_duty },
              ]}
            />
          </div>
        </>
      )}
    </div>
  );
}
