"use client";

import { useState, useRef, useEffect, FormEvent } from "react";
import Link from "next/link";
import { getToken, decodeToken, clearToken } from "@/lib/auth";

// ── Types ────────────────────────────────────────────────────────────────────
interface Message {
  role: "user" | "assistant";
  content: string;
  confidence?: number | null;
  sources?: string[];
  agentTrace?: string[];
  guardrailWarning?: string | null;
  intent?: string | null;
  checklist?: string[] | null;
  coveredSteps?: string[] | null;
  missingSteps?: string[] | null;
  trendDirection?: string | null;
  forecastValues?: number[] | null;
  timestamp: Date;
}

interface ApiChatResponse {
  response: string;
  confidence_score: number | null;
  sources: string[];
  chat_log_id: number | null;
  agent_trace?: string[];
  guardrail_warning?: string | null;
  intent?: string | null;
  checklist?: string[] | null;
  covered_steps?: string[] | null;
  missing_steps?: string[] | null;
  trend_direction?: string | null;
  forecast_values?: number[] | null;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Main Chat Page ────────────────────────────────────────────────────────────
export default function ChatPage() {
  const [userRole, setUserRole] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      content:
        "👋 Welcome to the **Expert Knowledge Copilot**. I am powered by a multi-agent LangGraph pipeline with automated intent classification, root-cause analysis, and real-time guardrail fact-checking.",
      timestamp: new Date(),
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isRecording, setIsRecording] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = getToken();
    if (token) {
      const payload = decodeToken(token);
      if (payload?.role) setUserRole(payload.role);
    }
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const toggleRecording = async () => {
    if (isRecording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
      return;
    }
    try {
      setError(null);
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      const chunks: BlobPart[] = [];

      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };

      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const audioBlob = new Blob(chunks, { type: "audio/wav" });
        const formData = new FormData();
        formData.append("file", audioBlob, "voice_query.wav");

        setLoading(true);
        try {
          const token = getToken();
          const voiceHeaders: Record<string, string> = {};
          if (token) voiceHeaders["Authorization"] = `Bearer ${token}`;

          const res = await fetch(`${API_URL}/api/voice/transcribe`, {
            method: "POST",
            headers: voiceHeaders,
            body: formData,
          });
          if (!res.ok) {
            const errText = await res.text();
            throw new Error(`Voice transcription failed (${res.status}): ${errText}`);
          }
          const data = await res.json();
          const userMsg: Message = {
            role: "user",
            content: `🎙️ ${data.transcription}`,
            timestamp: new Date(),
          };
          const chatData = data.response;
          const assistantMsg: Message = {
            role: "assistant",
            content: chatData.response,
            confidence: chatData.confidence_score,
            sources: chatData.sources,
            agentTrace: chatData.agent_trace,
            guardrailWarning: chatData.guardrail_warning,
            intent: chatData.intent,
            checklist: chatData.checklist,
            coveredSteps: chatData.covered_steps,
            missingSteps: chatData.missing_steps,
            trendDirection: chatData.trend_direction,
            forecastValues: chatData.forecast_values,
            timestamp: new Date(),
          };
          setMessages((prev) => [...prev, userMsg, assistantMsg]);
        } catch (err: unknown) {
          setError(err instanceof Error ? err.message : "Voice error");
        } finally {
          setLoading(false);
        }
      };

      mediaRecorder.start();
      setIsRecording(true);
    } catch (err: unknown) {
      setError("Microphone access denied or unsupported.");
    }
  };

  const sendMessage = async (e: FormEvent) => {
    e.preventDefault();
    const query = input.trim();
    if (!query || loading) return;

    const token = getToken();
    if (!token) {
      setError("Not logged in. Please click 'Log In' in the top header to authenticate.");
      setMessages((prev) => [
        ...prev,
        { role: "user", content: query, timestamp: new Date() },
        {
          role: "assistant",
          content: "⚠️ **Not Authenticated**: Please [Log In](/login) first. You can use `admin@example.com` / `admin123` or any seeded demo user.",
          timestamp: new Date(),
        },
      ]);
      setInput("");
      return;
    }

    const userMsg: Message = { role: "user", content: query, timestamp: new Date() };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);
    setError(null);

    try {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      };

      const res = await fetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers,
        body: JSON.stringify({ query }),
      });

      if (!res.ok) {
        const errText = await res.text();
        if (res.status === 401) {
          throw new Error("401 Session Expired or Invalid Token. Please log in again at /login.");
        }
        throw new Error(`API error ${res.status}: ${errText}`);
      }

      const data: ApiChatResponse = await res.json();

      const assistantMsg: Message = {
        role: "assistant",
        content: data.response,
        confidence: data.confidence_score,
        sources: data.sources,
        agentTrace: data.agent_trace,
        guardrailWarning: data.guardrail_warning,
        intent: data.intent,
        checklist: data.checklist,
        coveredSteps: data.covered_steps,
        missingSteps: data.missing_steps,
        trendDirection: data.trend_direction,
        forecastValues: data.forecast_values,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : "Unknown error";
      setError(errMsg);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `⚠️ Failed to reach the API. ${errMsg}`,
          timestamp: new Date(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-screen bg-background">
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <header className="border-b border-border bg-card/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-4xl mx-auto px-4 py-4 flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-primary/20 flex items-center justify-center">
            <span className="text-primary text-lg">⚙</span>
          </div>
          <div>
            <h1 className="text-sm font-semibold text-foreground">Expert Knowledge Copilot</h1>
            <p className="text-xs text-muted-foreground">Multi-Agent Maintenance Intelligence Platform</p>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              LangGraph Active
            </span>
            {userRole ? (
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 text-[11px] font-mono rounded bg-slate-800 text-slate-300 border border-slate-700">
                  {userRole}
                </span>
                <button
                  onClick={() => {
                    clearToken();
                    setUserRole(null);
                    window.location.href = "/login";
                  }}
                  className="px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
                >
                  Log Out
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500 hover:bg-emerald-600 text-slate-950 transition shadow-sm"
              >
                Log In
              </Link>
            )}
            <Link
              href="/admin/documents"
              className="px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/20 transition shadow-sm"
            >
              Admin Panel →
            </Link>
          </div>
        </div>
      </header>

      {/* ── Messages ───────────────────────────────────────────────────────── */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
          {messages.map((msg, idx) => (
            <MessageBubble key={idx} message={msg} />
          ))}
          {loading && <TypingIndicator />}
          <div ref={messagesEndRef} />
        </div>
      </main>

      {/* ── Input ──────────────────────────────────────────────────────────── */}
      <footer className="border-t border-border bg-card/50 backdrop-blur-sm">
        <div className="max-w-4xl mx-auto px-4 py-4">
          {error && (
            <p className="text-xs text-destructive mb-2 px-1">⚠ {error}</p>
          )}
          <form onSubmit={sendMessage} className="flex gap-3">
            <input
              id="chat-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about maintenance procedures, equipment specs, or request an RCA…"
              className="flex-1 bg-input border border-border rounded-lg px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring transition-all"
              disabled={loading}
              autoFocus
            />
            <button
              id="voice-record-btn"
              type="button"
              onClick={toggleRecording}
              disabled={loading}
              title={isRecording ? "Stop recording" : "Record voice query"}
              className={`px-4 py-3 rounded-lg text-sm font-medium transition-all flex items-center gap-1.5 ${
                isRecording
                  ? "bg-rose-500 text-white animate-pulse"
                  : "bg-secondary text-secondary-foreground hover:bg-secondary/80"
              }`}
            >
              <span>{isRecording ? "⏹" : "🎙️"}</span>
              <span className="hidden sm:inline">{isRecording ? "Recording…" : "Voice"}</span>
            </button>
            <button
              id="chat-submit-btn"
              type="submit"
              disabled={loading || !input.trim()}
              className="px-5 py-3 bg-primary text-primary-foreground rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 disabled:cursor-not-allowed transition-all active:scale-95"
            >
              {loading ? "Sending…" : "Send"}
            </button>
          </form>
          <p className="text-xs text-muted-foreground mt-2 text-center">
            Multi-Agent Maintenance Platform (13 Agents: Supervisor, Guardrail, RCA, Compliance, Trend Forecast & Voice)
          </p>
        </div>
      </footer>
    </div>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user";
  const [showTrace, setShowTrace] = useState(false);

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0 mt-1">
          <span className="text-primary text-sm">⚙</span>
        </div>
      )}
      <div className={`max-w-[80%] ${isUser ? "items-end" : "items-start"} flex flex-col gap-2`}>
        {/* Guardrail Warning Banner */}
        {!isUser && message.guardrailWarning && (
          <div className="w-full bg-amber-500/15 border border-amber-500/40 text-amber-200 rounded-lg px-3.5 py-2.5 text-xs flex items-start gap-2 shadow-sm">
            <span className="text-sm leading-none mt-0.5">⚠️</span>
            <div>
              <p className="font-semibold text-amber-300">Unverified Claim Warning</p>
              <p className="text-amber-200/90 mt-0.5">
                One or more claims in this answer could not be fully verified against source documents. Confidence score reduced.
              </p>
            </div>
          </div>
        )}

        {/* Message Content Bubble */}
        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed ${
            isUser
              ? "bg-primary text-primary-foreground rounded-tr-sm"
              : "bg-card border border-border text-foreground rounded-tl-sm"
          }`}
        >
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>

        {/* Compliance Safety Steps Status */}
        {!isUser && message.intent === "compliance" && (
          <div className="w-full space-y-2.5 mt-2">
            {/* Missing Steps (Red Banner / List) */}
            {message.missingSteps && message.missingSteps.length > 0 && (
              <div className="w-full bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-xl p-4 shadow-sm">
                <h4 className="text-xs font-bold text-rose-400 flex items-center gap-1.5 mb-2">
                  🚨 Missing Safety/Regulatory Steps
                </h4>
                <ul className="list-disc pl-5 text-xs text-rose-200/95 space-y-1.5">
                  {message.missingSteps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Covered Steps (Green List) */}
            {message.coveredSteps && message.coveredSteps.length > 0 && (
              <div className="w-full bg-emerald-500/5 border border-emerald-500/20 text-emerald-300 rounded-xl p-4 shadow-sm">
                <h4 className="text-xs font-semibold text-emerald-400 flex items-center gap-1.5 mb-2">
                  ✅ Compliant/Covered Steps
                </h4>
                <ul className="list-disc pl-5 text-xs text-emerald-300/90 space-y-1.5">
                  {message.coveredSteps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* Actionable Inspection Checklist */}
        {!isUser && message.checklist && message.checklist.length > 0 && (
          <div className="w-full bg-card border border-border rounded-xl p-4 mt-1 shadow-sm">
            <h4 className="text-xs font-semibold text-foreground flex items-center gap-1.5 mb-2">
              📋 Actionable Next-Inspection Checklist
            </h4>
            <ul className="list-disc pl-5 text-xs text-muted-foreground space-y-1.5">
              {message.checklist.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
            <div className="flex gap-2 mt-3">
              <button
                type="button"
                onClick={() => {
                  const text = message.checklist!.join("\n");
                  navigator.clipboard.writeText(text);
                  alert("Copied to clipboard!");
                }}
                className="px-2.5 py-1.5 rounded bg-secondary text-secondary-foreground hover:bg-secondary/80 text-[11px] font-medium transition"
              >
                Copy to Clipboard
              </button>
              <button
                type="button"
                onClick={() => {
                  const text = message.checklist!.join("\n");
                  const blob = new Blob([text], { type: "text/plain" });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `checklist-${new Date().toISOString().split("T")[0]}.txt`;
                  a.click();
                  URL.revokeObjectURL(url);
                }}
                className="px-2.5 py-1.5 rounded bg-primary/10 text-primary hover:bg-primary/20 text-[11px] font-medium transition"
              >
                Download as text
              </button>
            </div>
          </div>
        )}

        {/* Predictive Maintenance Forecast Card */}
        {!isUser && message.forecastValues && message.forecastValues.length > 0 && (
          <div className="w-full bg-blue-500/5 border border-blue-500/20 text-blue-300 rounded-xl p-4 mt-1 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <h4 className="text-xs font-semibold text-blue-400 flex items-center gap-1.5">
                📈 Prophet 4-Week Reliability Forecast
              </h4>
              {message.trendDirection && (
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                  message.trendDirection === "increasing" ? "bg-amber-500/20 text-amber-400 border border-amber-500/30" : "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                }`}>
                  Trend: {message.trendDirection}
                </span>
              )}
            </div>
            <div className="grid grid-cols-4 gap-2 mt-2">
              {message.forecastValues.map((val, idx) => (
                <div key={idx} className="bg-card/50 border border-blue-500/20 rounded-lg p-2 text-center">
                  <span className="block text-[10px] text-muted-foreground uppercase font-medium">Week +{idx + 1}</span>
                  <span className="block text-sm font-bold text-blue-300">{val} <span className="text-[10px] font-normal">fails</span></span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Metadata Footer */}
        <div className="flex flex-wrap items-center gap-2 px-1">
          <span className="text-xs text-muted-foreground">
            {message.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          </span>
          {!isUser && message.intent && (
            <span className="text-xs px-1.5 py-0.5 rounded bg-secondary text-secondary-foreground font-mono">
              intent: {message.intent}
            </span>
          )}
          {message.confidence != null && (
            <span
              className={`text-xs px-2 py-0.5 rounded-full font-semibold border ${
                message.confidence > 80
                  ? "bg-emerald-950/60 text-emerald-400 border-emerald-500/40"
                  : message.confidence > 50
                  ? "bg-amber-950/60 text-amber-400 border-amber-500/40"
                  : "bg-rose-950/60 text-rose-400 border-rose-500/40"
              }`}
            >
              Confidence: {Math.round(message.confidence)}%
            </span>
          )}
          {message.sources && message.sources.length > 0 && (
            <span className="text-xs text-primary">
              · {message.sources.length} source{message.sources.length > 1 ? "s" : ""}
            </span>
          )}
        </div>

        {/* Collapsible Agent Trace Section */}
        {!isUser && message.agentTrace && message.agentTrace.length > 0 && (
          <div className="w-full mt-1">
            <button
              type="button"
              onClick={() => setShowTrace(!showTrace)}
              className="text-xs text-muted-foreground hover:text-foreground flex items-center gap-1.5 transition-colors px-1"
            >
              <span>{showTrace ? "▼" : "▶"}</span>
              <span>How this was answered (Agent Trace)</span>
            </button>

            {showTrace && (
              <div className="mt-2 p-3 rounded-lg bg-muted/40 border border-border/60 text-xs space-y-2">
                <div className="flex items-center gap-1.5 flex-wrap">
                  {message.agentTrace.map((nodeName, idx) => (
                    <div key={idx} className="flex items-center gap-1.5">
                      <span className="px-2 py-1 rounded bg-card border border-border font-mono text-primary">
                        {nodeName}
                      </span>
                      {idx < message.agentTrace!.length - 1 && (
                        <span className="text-muted-foreground">→</span>
                      )}
                    </div>
                  ))}
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Processed via LangGraph state graph with mandatory fact-check guardrail verification.
                </p>
              </div>
            )}
          </div>
        )}
      </div>
      {isUser && (
        <div className="w-8 h-8 rounded-full bg-secondary flex items-center justify-center flex-shrink-0 mt-1">
          <span className="text-xs text-foreground">U</span>
        </div>
      )}
    </div>
  );
}

function TypingIndicator() {
  return (
    <div className="flex gap-3 justify-start">
      <div className="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0">
        <span className="text-primary text-sm">⚙</span>
      </div>
      <div className="bg-card border border-border rounded-2xl rounded-tl-sm px-4 py-3">
        <div className="flex gap-1 items-center h-5">
          <span className="w-1.5 h-1.5 bg-muted-foreground rounded-full animate-bounce [animation-delay:-0.3s]" />
          <span className="w-1.5 h-1.5 bg-muted-foreground rounded-full animate-bounce [animation-delay:-0.15s]" />
          <span className="w-1.5 h-1.5 bg-muted-foreground rounded-full animate-bounce" />
        </div>
      </div>
    </div>
  );
}
