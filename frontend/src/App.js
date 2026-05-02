import React, { useState, useEffect, useRef, useCallback } from 'react';
import './App.css';

// ─────────────────────────────────────────────
//  CONFIG
// ─────────────────────────────────────────────
const API = process.env.REACT_APP_API_URL || 'http://localhost:5000';

// ─────────────────────────────────────────────
//  MARKDOWN RENDERER
//  Handles: **bold**, _italic_, [text](url), bare URLs, \n newlines
// ─────────────────────────────────────────────
function Markdown({ text }) {
  if (!text) return null;
  const lines = text.split('\n');
  return (
    <>
      {lines.map((line, li) => {
        const parts = [];
        const regex = /\*\*(.*?)\*\*|_(.*?)_|\[([^\]]+)\]\((https?:\/\/[^)]+)\)|(https?:\/\/\S+)/g;
        let last = 0, m;
        while ((m = regex.exec(line)) !== null) {
          if (m.index > last) parts.push(<span key={`t${m.index}`}>{line.slice(last, m.index)}</span>);
          if (m[1] !== undefined) parts.push(<strong key={m.index}>{m[1]}</strong>);
          else if (m[2] !== undefined) parts.push(<em key={m.index}>{m[2]}</em>);
          else if (m[3] !== undefined)
            parts.push(<a key={m.index} href={m[4]} target="_blank" rel="noreferrer">{m[3]}</a>);
          else if (m[5] !== undefined)
            parts.push(<a key={m.index} href={m[5]} target="_blank" rel="noreferrer">{m[5]}</a>);
          last = m.index + m[0].length;
        }
        if (last < line.length) parts.push(<span key="tail">{line.slice(last)}</span>);
        return (
          <span key={li} className="md-line">
            {parts.length ? parts : <span>&nbsp;</span>}
            {li < lines.length - 1 && <br />}
          </span>
        );
      })}
    </>
  );
}

// ─────────────────────────────────────────────
//  TYPING INDICATOR
// ─────────────────────────────────────────────
function TypingIndicator() {
  return (
    <div className="message bot">
      <div className="avatar bot-avatar">N</div>
      <div className="bubble bot-bubble typing-bubble">
        <span className="dot" />
        <span className="dot" />
        <span className="dot" />
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
//  STEP PROGRESS BAR
// ─────────────────────────────────────────────
const STEPS = ['name_company', 'budget', 'timeline', 'location', 'result'];
const STEP_LABELS = { name_company: 'Identity', budget: 'Budget', timeline: 'Timeline', location: 'Location', result: 'Done' };

function ProgressBar({ currentStep }) {
  const idx = STEPS.indexOf(currentStep);
  const pct = idx < 0 ? 0 : Math.round(((idx) / (STEPS.length - 1)) * 100);
  return (
    <div className="progress-wrap">
      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <div className="progress-steps">
        {STEPS.slice(0, -1).map((s, i) => (
          <span
            key={s}
            className={`progress-step ${i < idx ? 'done' : i === idx ? 'active' : ''}`}
          >
            {STEP_LABELS[s]}
          </span>
        ))}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
//  SCORE PANEL
// ─────────────────────────────────────────────
function ScoreGauge({ value, max = 10, color }) {
  const pct = Math.round((value / max) * 100);
  const circumference = 2 * Math.PI * 40;
  const offset = circumference - (pct / 100) * circumference;
  return (
    <div className="gauge-wrap">
      <svg viewBox="0 0 100 100" className="gauge-svg">
        <circle cx="50" cy="50" r="40" className="gauge-track" />
        <circle
          cx="50" cy="50" r="40"
          className="gauge-fill"
          style={{
            stroke: color,
            strokeDasharray: circumference,
            strokeDashoffset: offset,
          }}
        />
      </svg>
      <div className="gauge-label">
        <span className="gauge-num" style={{ color }}>{value}</span>
        <span className="gauge-denom">/10</span>
      </div>
    </div>
  );
}

function MiniBar({ label, value, max, color }) {
  const pct = Math.round((value / max) * 100);
  return (
    <div className="mini-bar-row">
      <span className="mini-bar-label">{label}</span>
      <div className="mini-bar-track">
        <div className="mini-bar-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="mini-bar-val" style={{ color }}>{value}/{max}</span>
    </div>
  );
}

function ScorePanel({ summary, score, status }) {
  const [copied, setCopied] = useState(false);
  if (!summary) return null;

  const color =
    status === 'High Priority' ? 'var(--green)' :
    status === 'Standard'      ? 'var(--amber)' :
                                 'var(--red)';
  const bgColor =
    status === 'High Priority' ? 'var(--green-dim)' :
    status === 'Standard'      ? 'var(--amber-dim)' :
                                 'var(--red-dim)';

  const json = JSON.stringify(summary, null, 2);
  const breakdown = summary.score_breakdown || {};

  function copyJson() {
    navigator.clipboard.writeText(json);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="score-panel fade-in">
      {/* Header */}
      <div className="sp-header">
        <span className="sp-title">Lead Profile</span>
        <span className="sp-badge" style={{ background: bgColor, color }}>{status}</span>
      </div>

      {/* Gauge */}
      <div className="sp-gauge-row">
        <ScoreGauge value={score} color={color} />
        <div className="sp-gauge-meta">
          <p className="sp-gauge-status" style={{ color }}>{status}</p>
          <p className="sp-gauge-desc">
            {status === 'High Priority'
              ? 'Ready for immediate follow-up'
              : status === 'Standard'
              ? 'Warm lead — follow up within 24h'
              : 'Outside current scope'}
          </p>
        </div>
      </div>

      {/* Score breakdown bars */}
      {Object.keys(breakdown).length > 0 && (
        <div className="sp-breakdown">
          <p className="sp-section-label">Score Breakdown</p>
          <MiniBar label="Budget"   value={breakdown.budget}   max={4} color={color} />
          <MiniBar label="Timeline" value={breakdown.timeline} max={3} color={color} />
          <MiniBar label="Location" value={breakdown.location} max={3} color={color} />
        </div>
      )}

      {/* Lead fields */}
      <div className="sp-fields">
        <p className="sp-section-label">Lead Details</p>
        {[
          ['Name',     summary.lead_name],
          ['Company',  summary.company],
          ['Budget',   summary.budget],
          ['Timeline', summary.timeline],
          ['Location', summary.location],
        ].map(([label, val]) => (
          <div className="sp-row" key={label}>
            <span className="sp-row-label">{label}</span>
            <span className="sp-row-val">{val || '—'}</span>
          </div>
        ))}
      </div>

      {/* JSON output */}
      <div className="sp-json">
        <div className="sp-json-header">
          <span>System Output (JSON)</span>
          <button className="copy-btn" onClick={copyJson}>
            {copied ? '✓ Copied' : 'Copy'}
          </button>
        </div>
        <pre className="sp-json-code">{json}</pre>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
//  PLACEHOLDER PANEL
// ─────────────────────────────────────────────
function PlaceholderPanel({ currentStep }) {
  const idx = STEPS.indexOf(currentStep);
  const stepsDone = idx > 0 ? STEPS.slice(0, idx) : [];
  return (
    <div className="placeholder-panel">
      <div className="ph-icon">◈</div>
      <p className="ph-title">Lead Profile</p>
      <p className="ph-body">
        Complete the 3-step qualification to see the scored lead summary and system JSON output.
      </p>
      <div className="ph-steps">
        {['Name & Company', 'Budget', 'Timeline', 'Location'].map((s, i) => (
          <div className={`ph-step ${i < stepsDone.length ? 'ph-done' : i === stepsDone.length ? 'ph-active' : ''}`} key={s}>
            <span className="ph-step-num">
              {i < stepsDone.length ? '✓' : i + 1}
            </span>
            <span className="ph-step-label">{s}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
//  MAIN APP
// ─────────────────────────────────────────────
export default function App() {
  const [messages,    setMessages]    = useState([]);
  const [input,       setInput]       = useState('');
  const [step,        setStep]        = useState('intro');
  const [sessionData, setSessionData] = useState({});
  const [isTyping,    setIsTyping]    = useState(false);
  const [leadSummary, setLeadSummary] = useState(null);
  const [score,       setScore]       = useState(null);
  const [status,      setStatus]      = useState(null);
  const [isFinished,  setIsFinished]  = useState(false);
  const [error,       setError]       = useState(null);

  const bottomRef = useRef(null);
  const inputRef  = useRef(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isTyping]);

  // Focus input when typing stops
  useEffect(() => {
    if (!isTyping && !isFinished) {
      inputRef.current?.focus();
    }
  }, [isTyping, isFinished]);

  const startConversation = useCallback(async () => {
    setIsTyping(true);
    setError(null);
    try {
      const res  = await fetch(`${API}/api/start`, { method: 'POST' });
      const data = await res.json();
      setIsTyping(false);
      setMessages([{ role: 'bot', text: data.message, id: Date.now() }]);
      setStep(data.next_step);
    } catch {
      setIsTyping(false);
      setError('Cannot connect to backend. Make sure Flask is running on port 5000.');
    }
  }, []);

  useEffect(() => { startConversation(); }, [startConversation]);

  async function sendMessage() {
    const text = input.trim();
    if (!text || isFinished || isTyping) return;

    const userMsg = { role: 'user', text, id: Date.now() };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsTyping(true);
    setError(null);

    try {
      const res  = await fetch(`${API}/api/message`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ step, user_input: text, session_data: sessionData }),
      });
      const data = await res.json();

      // Natural typing delay: 400-800ms based on response length
      const delay = Math.min(400 + data.message.length * 1.5, 900);
      await new Promise(r => setTimeout(r, delay));

      setIsTyping(false);
      setMessages(prev => [...prev, { role: 'bot', text: data.message, id: Date.now() }]);
      setStep(data.next_step);
      if (data.session_data) setSessionData(data.session_data);
      if (data.lead_summary) {
        setLeadSummary(data.lead_summary);
        setScore(data.score);
        setStatus(data.status);
        setIsFinished(true);
      }
    } catch {
      setIsTyping(false);
      setError('Something went wrong. Please try again.');
    }
  }

  function handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  function restart() {
    setMessages([]);
    setInput('');
    setStep('intro');
    setSessionData({});
    setIsTyping(false);
    setLeadSummary(null);
    setScore(null);
    setStatus(null);
    setIsFinished(false);
    setError(null);
    startConversation();
  }

  // Smart placeholder text per step
  const placeholder =
    step === 'name_company' ? 'e.g. Jane Smith, Acme Corp' :
    step === 'budget'       ? 'e.g. around $10k or $5k–$15k' :
    step === 'timeline'     ? 'e.g. immediately or within 30 days' :
    step === 'location'     ? 'e.g. New York, USA or Lahore, Pakistan' :
                              'Type your message…';

  return (
    <div className="shell">
      {/* ── LEFT: Chat ── */}
      <div className="chat-panel">
        {/* Header */}
        <header className="chat-header">
          <div className="logo">
            <div className="logo-mark">N</div>
            <div className="logo-text">
              <span className="logo-name">NEXUS</span>
              <span className="logo-sub">STRATEGY</span>
            </div>
          </div>
          <div className="header-right">
            <div className="online-pill">
              <span className="online-dot" />
              <span>Online</span>
            </div>
          </div>
        </header>

        {/* Progress */}
        {!isFinished && step !== 'intro' && (
          <ProgressBar currentStep={step} />
        )}

        {/* Messages */}
        <div className="messages">
          {error && (
            <div className="error-banner">{error}</div>
          )}

          {messages.map((msg) => (
            <div key={msg.id} className={`message ${msg.role}`}>
              {msg.role === 'bot' && <div className="avatar bot-avatar">N</div>}
              <div className={`bubble ${msg.role === 'bot' ? 'bot-bubble' : 'user-bubble'}`}>
                <Markdown text={msg.text} />
              </div>
              {msg.role === 'user' && <div className="avatar user-avatar">U</div>}
            </div>
          ))}

          {isTyping && <TypingIndicator />}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div className="input-area">
          {isFinished ? (
            <button className="restart-btn" onClick={restart}>
              ↺ Start New Conversation
            </button>
          ) : (
            <div className="input-row">
              <input
                ref={inputRef}
                type="text"
                className="chat-input"
                placeholder={placeholder}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKey}
                disabled={isTyping}
                autoComplete="off"
                autoFocus
              />
              <button
                className="send-btn"
                onClick={sendMessage}
                disabled={isTyping || !input.trim()}
                aria-label="Send"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
                  stroke="currentColor" strokeWidth="2.2"
                  strokeLinecap="round" strokeLinejoin="round">
                  <line x1="22" y1="2" x2="11" y2="13"/>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                </svg>
              </button>
            </div>
          )}
          <p className="input-hint">
            {isFinished
              ? 'Conversation complete — see lead profile →'
              : 'Press Enter to send · Shift+Enter for newline'}
          </p>
        </div>
      </div>

      {/* ── RIGHT: Side Panel ── */}
      <aside className="side-panel">
        {leadSummary
          ? <ScorePanel summary={leadSummary} score={score} status={status} />
          : <PlaceholderPanel currentStep={step} />
        }
      </aside>
    </div>
  );
}
