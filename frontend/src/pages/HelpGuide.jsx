import React, { useEffect, useState, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Bot, Send, ArrowRight, FileText, Download,
  CheckCircle2, Sparkles, BookOpenCheck, ShieldCheck,
} from 'lucide-react';
import api from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import Button from '../components/common/Button';

export default function HelpGuide() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [guides, setGuides] = useState([]);
  const [chatInput, setChatInput] = useState('');
  const [sending, setSending] = useState(false);
  const [messages, setMessages] = useState([]);

  const [docOpen, setDocOpen] = useState(false);
  const [docContent, setDocContent] = useState('');
  const [docFilename, setDocFilename] = useState('MEDIOPS_Guide.md');
  const chatEndRef = useRef(null);
  const initialHandled = useRef(false);

  const loadRoleGuides = useCallback(async () => {
    try {
      const { data } = await api.get('/knowledge/guide');
      setGuides(data.guides || []);
    } catch {
      addToast('Failed to load role guide.', 'error');
    }
  }, [addToast]);

  const askChatbot = useCallback(async (text) => {
    const msg = (text ?? chatInput).trim();
    if (!msg || sending) return;
    const history = messages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, { role: 'user', content: msg }]);
    setChatInput('');
    setSending(true);
    try {
      const { data } = await api.post('/knowledge/chatbot', { message: msg, history });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: data.reply,
          ai_mode: data.ai_mode,
          suggested_links: data.suggested_links || [],
        },
      ]);
    } catch {
      addToast('Chatbot failed to answer right now.', 'error');
    } finally {
      setSending(false);
    }
  }, [chatInput, sending, messages, addToast]);

  useEffect(() => {
    if (!user) return;
    setMessages([
      {
        role: 'assistant',
        content: `Welcome ${user.full_name}! I am your MEDIOPS ${user.role} Chatbot. All answers and navigation links here are strictly scoped to your ${user.role} workspace. Ask any question below!`,
        suggested_links: [],
      },
    ]);
    loadRoleGuides();
  }, [user, loadRoleGuides]);

  useEffect(() => {
    const initialQ = searchParams.get('q');
    if (initialQ && !initialHandled.current && user) {
      initialHandled.current = true;
      askChatbot(initialQ);
    }
  }, [searchParams, user, askChatbot]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleLoadDocument = async (download = false) => {
    try {
      const { data } = await api.get('/knowledge/guide/document');
      const text = data.content || '';
      const fname = data.filename || 'MEDIOPS_Role_Guide.md';
      setDocContent(text);
      setDocFilename(fname);
      if (download) {
        const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = fname;
        a.click();
        URL.revokeObjectURL(url);
        addToast(`${user?.role} guide downloaded.`, 'success');
      } else {
        setDocOpen((o) => !o);
      }
    } catch {
      addToast('Unable to load role guide document.', 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-950 flex items-center gap-2.5">
            <Bot className="w-6 h-6 text-teal-600" /> {user?.role} AI Assistant &amp; Navigation Guide
          </h1>
          <p className="text-sm text-slate-500 mt-0.5 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
            Role-separated Q&amp;A chatbot and step-by-step guides strictly for <strong className="text-[#0B3A63]">{user?.role}</strong>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" icon={FileText} onClick={() => handleLoadDocument(false)}>
            {docOpen ? 'Hide My Role Guide' : `View ${user?.role} Guide Doc`}
          </Button>
          <Button variant="teal" size="sm" icon={Download} onClick={() => handleLoadDocument(true)}>
            Download {user?.role} Guide
          </Button>
        </div>
      </div>

      {/* Role-Strict Interactive Chatbot */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3 h-fit">
          <h2 className="text-sm font-bold text-navy-950">
            {user?.role} Questions ({guides.length})
          </h2>
          <p className="text-xs text-slate-500">
            Click any {user?.role}-specific question below to get exact steps and a direct page button:
          </p>
          <div className="space-y-2">
            {guides.map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => askChatbot(g.question)}
                className="w-full text-left text-xs font-medium text-[#0B3A63] bg-sky-50/80 hover:bg-sky-100 border border-sky-200 px-3 py-2.5 rounded-xl transition-colors"
              >
                <span className="block font-bold text-[10px] uppercase tracking-wider text-teal-700 mb-0.5">
                  {g.category}
                </span>
                {g.question}
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 shadow-xs flex flex-col min-h-[520px]">
          <div className="px-5 py-3.5 border-b border-slate-200 bg-slate-50/80 flex items-center justify-between rounded-t-2xl">
            <div className="flex items-center gap-2">
              <Bot className="w-5 h-5 text-teal-600" />
              <span className="text-sm font-bold text-navy-950">MEDIOPS {user?.role} Chatbot</span>
            </div>
            <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
              Role Isolated: {user?.role}
            </span>
          </div>

          <div className="flex-1 p-5 space-y-4 overflow-y-auto max-h-[460px] bg-slate-50/40">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[90%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-[#0B3A63] text-white rounded-br-xs'
                      : 'bg-white border border-slate-200 text-slate-800 rounded-bl-xs shadow-2xs'
                  }`}
                >
                  {m.content}
                  {m.ai_mode && (
                    <p className="text-[10px] text-slate-400 mt-2">
                      Engine: {m.ai_mode}
                    </p>
                  )}
                </div>

                {m.role === 'assistant' && m.suggested_links?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {m.suggested_links.map((link, lIdx) => (
                      <React.Fragment key={`${link.route}-${lIdx}`}>
                        <Button
                          variant="teal"
                          size="sm"
                          onClick={() => navigate(link.route)}
                          className="inline-flex items-center gap-1.5"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> {link.button_label} <ArrowRight className="w-3.5 h-3.5" />
                        </Button>
                        {link.secondary_route && (
                          <Button variant="outline" size="sm" onClick={() => navigate(link.secondary_route)}>
                            {link.secondary_label}
                          </Button>
                        )}
                      </React.Fragment>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="text-xs text-slate-500 flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-teal-600 animate-pulse" /> Generating {user?.role} steps...
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              askChatbot(chatInput);
            }}
            className="p-4 border-t border-slate-200 bg-white flex items-center gap-2.5 rounded-b-2xl"
          >
            <input
              type="text"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              placeholder={
                user?.role === 'Patient'
                  ? "Ask a Patient question (e.g. 'how do I check my bills and bed?')..."
                  : `Ask a ${user?.role} question (e.g. 'how to allocate bed')...`
              }
              className="flex-1 px-4 py-2.5 text-sm bg-slate-50 border border-slate-300 rounded-xl text-slate-900 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <Button type="submit" variant="primary" icon={Send} loading={sending}>
              Ask Chatbot
            </Button>
          </form>
        </div>
      </div>

      {docOpen && (
        <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-5 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
            <span className="text-sm font-bold text-navy-950 flex items-center gap-2">
              <BookOpenCheck className="w-4 h-4 text-teal-600" /> {docFilename} ({user?.role} Only)
            </span>
            <Button variant="outline" size="xs" onClick={() => setDocOpen(false)}>Close</Button>
          </div>
          <pre className="p-5 text-xs text-slate-700 whitespace-pre-wrap font-mono max-h-96 overflow-y-auto leading-relaxed">
            {docContent}
          </pre>
        </div>
      )}
    </div>
  );
}
