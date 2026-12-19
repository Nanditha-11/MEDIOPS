import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bot, X, Send, ArrowRight, Sparkles, Maximize2 } from 'lucide-react';
import api from '../../services/api';
import { useAuth } from '../../context/AuthContext';

export default function RoleChatbotWidget() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [quickPrompts, setQuickPrompts] = useState([]);
  const [messages, setMessages] = useState([]);
  const endRef = useRef(null);

  useEffect(() => {
    if (!user) return;
    setMessages([
      {
        role: 'assistant',
        content: `Hello ${user.full_name}! I am your MEDIOPS ${user.role} Assistant. Ask me any question about ${user.role} workflows and I will guide you step-by-step with direct page links.`,
        suggested_links: [],
      },
    ]);
    api
      .get('/knowledge/guide')
      .then(({ data }) => {
        setQuickPrompts((data.guides || []).slice(0, 3));
      })
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, open]);

  if (!user) return null;

  const sendMessage = async (text) => {
    const msg = (text ?? input).trim();
    if (!msg || sending) return;
    const history = messages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, { role: 'user', content: msg }]);
    setInput('');
    setSending(true);
    try {
      const { data } = await api.post('/knowledge/chatbot', {
        message: msg,
        history,
      });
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
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: 'Unable to reach MEDIOPS Assistant right now. Please try Help & Role Guide from the sidebar.',
          suggested_links: [{ route: '/help-guide', button_label: 'Open Help & Role Guide' }],
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50 no-print">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-3 rounded-full bg-[#0B3A63] hover:bg-[#082c4c] text-white text-xs font-bold shadow-xl border border-white/20 transition-transform hover:scale-[1.02]"
          aria-label="Open MEDIOPS Role Chatbot"
        >
          <Bot className="w-4 h-4 text-teal-300" />
          <span>MEDIOPS Chatbot</span>
        </button>
      ) : (
        <div className="w-[360px] max-w-[calc(100vw-2rem)] h-[500px] max-h-[calc(100vh-4rem)] bg-white rounded-2xl border border-slate-200 shadow-2xl flex flex-col overflow-hidden">
          <div className="px-4 py-3 bg-[#0B3A63] text-white flex items-center justify-between gap-2 shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-8 h-8 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
                <Bot className="w-4 h-4 text-teal-300" />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-bold truncate">MEDIOPS {user.role} Chatbot</p>
                <p className="text-[10px] text-teal-200 truncate">Role-isolated steps &amp; quick links</p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  navigate('/help-guide');
                }}
                className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white"
                title="Open full chatbot page"
              >
                <Maximize2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1.5 rounded-lg hover:bg-white/10 text-white/80 hover:text-white"
                aria-label="Close chatbot"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-slate-50/70">
            {messages.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[90%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-teal-600 text-white rounded-br-xs'
                      : 'bg-white border border-slate-200 text-slate-800 rounded-bl-xs shadow-2xs'
                  }`}
                >
                  {m.content}
                </div>
                {m.role === 'assistant' && m.suggested_links?.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {m.suggested_links.map((link, idx) => (
                      <button
                        key={`${link.route}-${idx}`}
                        type="button"
                        onClick={() => {
                          setOpen(false);
                          navigate(link.route);
                        }}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#0B3A63] hover:bg-[#082c4c] text-white text-[11px] font-semibold shadow-2xs"
                      >
                        <span>{link.button_label}</span>
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="text-[11px] text-slate-500 flex items-center gap-1.5 px-1">
                <Sparkles className="w-3.5 h-3.5 text-teal-600 animate-pulse" /> Thinking...
              </div>
            )}
            <div ref={endRef} />
          </div>

          {quickPrompts.length > 0 && messages.length <= 1 && (
            <div className="px-3 py-2 border-t border-slate-100 bg-white flex flex-wrap gap-1.5">
              {quickPrompts.map((q) => (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => sendMessage(q.question)}
                  className="text-left text-[11px] font-medium text-[#0B3A63] bg-sky-50 hover:bg-sky-100 border border-sky-200 px-2.5 py-1 rounded-lg truncate max-w-full"
                >
                  {q.question}
                </button>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="p-2.5 border-t border-slate-200 bg-white flex items-center gap-2 shrink-0"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={`Ask as ${user.role}...`}
              className="flex-1 px-3 py-2 text-xs bg-slate-50 border border-slate-300 rounded-xl focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="p-2 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white"
              aria-label="Send chat message"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
