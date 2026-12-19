import React, { useEffect, useState, useCallback } from 'react';
import { Star, CalendarCheck, Send } from 'lucide-react';
import api from '../../services/api';
import { useToast } from '../../context/ToastContext';
import StatusBadge from '../../components/common/StatusBadge';
import Button from '../../components/common/Button';
import { SelectField, TextareaField } from '../../components/common/FormFields';

export default function PatientPortalFeedback() {
  const { addToast } = useToast();
  const [followUps, setFollowUps] = useState([]);
  const [feedbackList, setFeedbackList] = useState([]);
  const [rating, setRating] = useState('5');
  const [comments, setComments] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [fuRes, fbRes] = await Promise.all([
        api.get('/follow-ups'),
        api.get('/patient-feedback'),
      ]);
      setFollowUps(fuRes.data);
      setFeedbackList(fbRes.data);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await api.post('/patient-feedback', { rating: Number(rating), comments });
      addToast('Thank you! Your feedback has been submitted.', 'success');
      setComments('');
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || 'Failed to submit feedback.', 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-950">Follow-Ups & Care Feedback</h1>
        <p className="text-sm text-slate-500">Track upcoming follow-up visits and share feedback on your hospital experience.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
            <CalendarCheck className="w-4 h-4 text-teal-600" /> Scheduled Follow-Up Appointments
          </h3>
          {followUps.length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">No follow-up appointments scheduled yet.</p>
          ) : (
            <div className="space-y-2.5">
              {followUps.map((f) => (
                <div key={f.id} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-center justify-between gap-3 text-xs">
                  <div>
                    <p className="font-bold text-navy-950">{f.doctor_name}</p>
                    <p className="text-slate-600">Date: <strong>{f.follow_up_date}</strong></p>
                    <p className="text-slate-500 mt-0.5">{f.notes}</p>
                  </div>
                  <StatusBadge status={f.status} />
                </div>
              ))}
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-4">
          <h3 className="text-sm font-bold text-navy-950 flex items-center gap-2">
            <Star className="w-4 h-4 text-amber-500" /> Submit Hospital Feedback
          </h3>
          <SelectField
            label="Overall Care Rating"
            value={rating}
            onChange={(e) => setRating(e.target.value)}
            options={[
              { value: '5', label: '5 — Excellent Care' },
              { value: '4', label: '4 — Good' },
              { value: '3', label: '3 — Average' },
              { value: '2', label: '2 — Needs Improvement' },
              { value: '1', label: '1 — Poor' },
            ]}
          />
          <TextareaField
            label="Your Comments"
            required
            value={comments}
            onChange={(e) => setComments(e.target.value)}
            placeholder="Share your experience with our doctors, nurses, and facilities..."
          />
          <Button type="submit" variant="teal" icon={Send} loading={submitting}>
            Submit Feedback
          </Button>

          {feedbackList.length > 0 && (
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <p className="text-xs font-bold uppercase tracking-wider text-slate-500">Your Submitted Feedback</p>
              {feedbackList.map((fb) => (
                <div key={fb.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
                  <p className="font-bold text-navy-900">Rating: {fb.rating}/5</p>
                  <p className="text-slate-600 mt-0.5">{fb.comments}</p>
                </div>
              ))}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
