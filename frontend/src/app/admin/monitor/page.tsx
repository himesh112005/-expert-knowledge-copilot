"use client";

import React, { useState, useEffect } from "react";
import { getToken } from "@/lib/auth";

interface ChatLogItem {
  id: number;
  query: string;
  response: string;
  confidence_score: number | null;
  agent_trace: string[];
  agent_latencies?: { agent: string; latency_ms: number }[];
  created_at: string;
}

interface ReviewQueueItem {
  id: number;
  query: string;
  response: string;
  confidence_score: number | null;
  agent_trace: string[];
  agent_latencies?: { agent: string; latency_ms: number }[];
  created_at: string;
  needs_review: boolean;
  feedback: {
    id: number;
    thumbs_up_down: boolean | null;
    note: string | null;
  } | null;
}


interface ConflictFlagItem {
  id: number;
  document_ids: number[];
  description: string;
  resolved: boolean;
  flag_type: "conflict" | "compliance_gap";
}

interface ReportItem {
  id: number;
  title: string;
  summary: string;
  metrics: Record<string, any>;
  created_at: string;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function AgentMonitorPage() {
  const [logs, setLogs] = useState<ChatLogItem[]>([]);
  const [reviewQueue, setReviewQueue] = useState<ReviewQueueItem[]>([]);
  const [conflicts, setConflicts] = useState<ConflictFlagItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingQueue, setLoadingQueue] = useState(true);
  const [loadingConflicts, setLoadingConflicts] = useState(true);
  const [loadingReports, setLoadingReports] = useState(true);
  const [generatingReport, setGeneratingReport] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());
  const [confidenceFilter, setConfidenceFilter] = useState<string>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const fetchLogs = async () => {
    setLoading(true);
    setError(null);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/chat-logs?limit=50`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        throw new Error(`Failed to load logs (${res.status})`);
      }
      const data = await res.json();
      setLogs(data);
    } catch (err: any) {
      setError(err.message || "Could not fetch chat logs");
    } finally {
      setLoading(false);
    }
  };

  const fetchReviewQueue = async () => {
    setLoadingQueue(true);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/review-queue`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setReviewQueue(data);
      }
    } catch (err: any) {
      console.error("Could not fetch review queue", err);
    } finally {
      setLoadingQueue(false);
    }
  };

  const markReviewed = async (id: number) => {
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/review-queue/${id}/resolve`, {
        method: "PATCH",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        fetchReviewQueue();
        fetchLogs();
      } else {
        alert("Failed to mark as reviewed");
      }
    } catch (err: any) {
      alert("Error marking as reviewed: " + err.message);
    }
  };

  const fetchConflicts = async () => {
    setLoadingConflicts(true);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/conflicts`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setConflicts(data);
      }
    } catch (err: any) {
      console.error("Could not fetch conflicts", err);
    } finally {
      setLoadingConflicts(false);
    }
  };

  const resolveConflict = async (id: number, note: string = "") => {
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/conflicts/${id}/resolve?note=${encodeURIComponent(note)}`, {
        method: "PATCH",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        fetchConflicts();
      } else {
        alert("Failed to resolve conflict");
      }
    } catch (err: any) {
      alert("Error resolving conflict: " + err.message);
    }
  };

  const fetchReports = async () => {
    setLoadingReports(true);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/reports`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        const data = await res.json();
        setReports(data);
      }
    } catch (err) {
      console.error("Failed to load reports", err);
    } finally {
      setLoadingReports(false);
    }
  };

  const generateNewReport = async () => {
    setGeneratingReport(true);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/reports/generate`, {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (res.ok) {
        await fetchReports();
      } else {
        alert("Failed to generate report");
      }
    } catch (err: any) {
      alert("Error generating report: " + err.message);
    } finally {
      setGeneratingReport(false);
    }
  };

  useEffect(() => {
    fetchLogs();
    fetchReviewQueue();
    fetchConflicts();
    fetchReports();
  }, []);

  const toggleExpand = (id: number) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  // Filter logic
  const filteredLogs = logs.filter((item) => {
    // Confidence Filter
    const score = item.confidence_score ?? 0;
    if (confidenceFilter === "high" && score <= 80) return false;
    if (confidenceFilter === "mid" && (score <= 50 || score > 80)) return false;
    if (confidenceFilter === "low" && score > 50) return false;

    // Search filter
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchQuery = item.query.toLowerCase().includes(q);
      const matchResponse = item.response.toLowerCase().includes(q);
      if (!matchQuery && !matchResponse) return false;
    }

    return true;
  });

  // Agent pill color map
  const getAgentColor = (agentName: string) => {
    return "bg-zinc-900 text-zinc-200 border-zinc-700";
  };

  const highCount = logs.filter((l) => (l.confidence_score ?? 0) > 80).length;
  const midCount = logs.filter(
    (l) => (l.confidence_score ?? 0) > 50 && (l.confidence_score ?? 0) <= 80
  ).length;
  const lowCount = logs.filter((l) => (l.confidence_score ?? 0) <= 50).length;

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Page Title & Analytics Summary */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Multi-Agent Execution Monitor
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Real-time telemetry, routing trace pills, and confidence inspection across LangGraph agents.
          </p>
        </div>

        <div className="grid grid-cols-4 gap-3">
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">Total Logs</span>
            <span className="text-lg font-bold text-white">{logs.length}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-700 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-300 block">&gt; 80% Conf</span>
            <span className="text-lg font-bold text-white">{highCount}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">50–80% Conf</span>
            <span className="text-lg font-bold text-zinc-300">{midCount}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">&lt; 50% Conf</span>
            <span className="text-lg font-bold text-zinc-300">{lowCount}</span>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-zinc-900 border border-zinc-700 rounded-xl p-4 text-zinc-200 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="text-zinc-400 hover:text-white text-xs font-medium underline"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* ── Feedback Review Queue ── */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm p-6 space-y-4">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            🚨 Feedback Review Queue
            {reviewQueue.length > 0 && (
              <span className="px-2.5 py-0.5 rounded-full text-xs bg-zinc-800 text-zinc-200 border border-zinc-700">
                {reviewQueue.length} items
              </span>
            )}
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Queries with low confidence score (&lt; 50%) or downvoted by users.
          </p>
        </div>

        {loadingQueue ? (
          <div className="text-center text-zinc-400 text-xs py-4">Loading queue...</div>
        ) : reviewQueue.length === 0 ? (
          <div className="text-center text-zinc-400 text-xs py-6 border border-dashed border-zinc-800 rounded-xl bg-zinc-950">
            ✓ All quiet! No items require review.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase bg-zinc-950/80">
                  <th className="px-4 py-3 w-1/3">Query & Feedback</th>
                  <th className="px-4 py-3">Assistant Answer</th>
                  <th className="px-4 py-3 w-28">Confidence</th>
                  <th className="px-4 py-3 w-32">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60 text-xs">
                {reviewQueue.map((item) => (
                  <tr key={item.id} className="hover:bg-zinc-800/20 transition align-top">
                    <td className="px-4 py-4 space-y-1.5">
                      <div className="font-medium text-zinc-200">{item.query}</div>
                      {item.feedback && (
                        <div className="p-2 rounded bg-zinc-950 border border-zinc-800 text-[11px] text-zinc-300">
                          <strong>Feedback:</strong> {item.feedback.thumbs_up_down === false ? "👎 Downvoted" : "👍 Upvoted"}
                          {item.feedback.note && <p className="mt-0.5 italic">"{item.feedback.note}"</p>}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-4 text-zinc-300 whitespace-pre-wrap leading-relaxed">
                      {item.response}
                    </td>
                    <td className="px-4 py-4">
                      {item.confidence_score !== null && (
                        <span className={`inline-flex px-2 py-0.5 rounded font-mono ${
                          item.confidence_score < 50
                            ? "bg-zinc-950 text-zinc-400 border border-zinc-800"
                            : "bg-zinc-800 text-zinc-200 border border-zinc-700"
                        }`}>
                          {item.confidence_score.toFixed(1)}%
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-4">
                      <button
                        onClick={() => markReviewed(item.id)}
                        className="px-3 py-1.5 rounded-lg bg-white text-black font-semibold hover:bg-zinc-200 text-xs transition duration-150 active:scale-95 shadow-sm"
                      >
                        Mark Reviewed
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Conflict & Compliance Log ── */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm p-6 space-y-4">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            ⚠️ Conflict & Compliance Log
            {conflicts.length > 0 && (
              <span className="px-2.5 py-0.5 rounded-full text-xs bg-zinc-800 text-zinc-200 border border-zinc-700">
                {conflicts.length} items
              </span>
            )}
          </h2>
          <p className="text-xs text-zinc-400 mt-1">
            Specification conflicts between documents and safety regulatory gaps logged by compliance checks.
          </p>
        </div>

        {loadingConflicts ? (
          <div className="text-center text-zinc-400 text-xs py-4">Loading log...</div>
        ) : conflicts.length === 0 ? (
          <div className="text-center text-zinc-400 text-xs py-6 border border-dashed border-zinc-800 rounded-xl bg-zinc-950">
            ✓ All clear! No specification conflicts or safety gaps detected.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase bg-zinc-950/80">
                  <th className="px-4 py-3 w-28">Type</th>
                  <th className="px-4 py-3">Description</th>
                  <th className="px-4 py-3 w-40">Document IDs</th>
                  <th className="px-4 py-3 w-32">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60 text-xs">
                {conflicts.map((item) => (
                  <tr key={item.id} className="hover:bg-zinc-800/20 transition align-top">
                    <td className="px-4 py-4">
                      {item.flag_type === "compliance_gap" ? (
                        <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 border border-zinc-700 font-mono text-[10px]">
                          SAFETY GAP
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-zinc-800 text-zinc-300 border border-zinc-700 font-mono text-[10px]">
                          CONFLICT
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-4 text-zinc-200 font-medium whitespace-pre-wrap">
                      {item.description}
                    </td>
                    <td className="px-4 py-4 text-zinc-400 font-mono">
                      {JSON.stringify(item.document_ids)}
                    </td>
                    <td className="px-4 py-4">
                      <button
                        onClick={() => {
                          const note = prompt("Enter resolution note:") || "";
                          resolveConflict(item.id, note);
                        }}
                        className="px-3 py-1.5 rounded-lg bg-white text-black font-semibold hover:bg-zinc-200 text-xs transition duration-150 active:scale-95 shadow-sm"
                      >
                        Resolve
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Filter & Search Bar */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-4 flex flex-col sm:flex-row gap-4 items-center justify-between backdrop-blur-sm">
        <div className="flex items-center space-x-3 w-full sm:w-auto">
          <label className="text-xs font-semibold text-zinc-400 uppercase tracking-wider shrink-0">
            Confidence Filter:
          </label>
          <select
            value={confidenceFilter}
            onChange={(e) => setConfidenceFilter(e.target.value)}
            className="bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm text-zinc-200 focus:outline-none focus:border-zinc-500 transition"
          >
            <option value="all">All Confidence Levels</option>
            <option value="high">High Confidence (&gt; 80%)</option>
            <option value="mid">Moderate Confidence (50% – 80%)</option>
            <option value="low">Low Confidence (&lt; 50%)</option>
          </select>
        </div>

        <div className="flex items-center space-x-3 w-full sm:w-80">
          <input
            type="text"
            placeholder="Search queries or responses..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-zinc-500 transition"
          />
          <button
            onClick={fetchLogs}
            className="px-3.5 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-white text-xs font-medium transition shrink-0"
          >
            Refresh
          </button>
        </div>
      </div>

      {/* Monitor Table */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm">
        {loading ? (
          <div className="p-12 text-center text-zinc-400 text-sm">
            Loading agent telemetry logs...
          </div>
        ) : filteredLogs.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-zinc-400 text-sm">No matching chat logs found.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase tracking-wider bg-zinc-950/80">
                  <th className="px-6 py-3.5 w-64">Query</th>
                  <th className="px-6 py-3.5">Response</th>
                  <th className="px-6 py-3.5 w-36">Confidence</th>
                  <th className="px-6 py-3.5 w-64">Agent Trace</th>
                  <th className="px-6 py-3.5 w-36">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60 text-sm">
                {filteredLogs.map((item) => {
                  const isExpanded = expandedIds.has(item.id);
                  const shortResponse =
                    item.response.length > 100 && !isExpanded
                      ? item.response.slice(0, 100) + "..."
                      : item.response;

                  const score = item.confidence_score;
                  const isHigh = score !== null && score > 80;
                  const isMid =
                    score !== null && score > 50 && score <= 80;

                  return (
                    <tr
                      key={item.id}
                      className="hover:bg-zinc-800/30 transition-colors align-top"
                    >
                      <td className="px-6 py-4 font-medium text-zinc-200">
                        <div className="line-clamp-2">{item.query}</div>
                        <div className="text-[10px] text-zinc-500 font-mono mt-1">
                          Log #{item.id}
                        </div>
                      </td>

                      <td className="px-6 py-4 text-zinc-300">
                        <div className="whitespace-pre-wrap leading-relaxed text-xs">
                          {shortResponse}
                        </div>
                        {item.response.length > 100 && (
                          <button
                            onClick={() => toggleExpand(item.id)}
                            className="mt-1.5 text-xs font-medium text-white hover:underline transition focus:outline-none"
                          >
                            {isExpanded ? "← Show less" : "Read more →"}
                          </button>
                        )}
                      </td>

                      <td className="px-6 py-4">
                        {score === null ? (
                          <span className="text-xs text-zinc-500">N/A</span>
                        ) : isHigh ? (
                          <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-zinc-800 text-white border border-zinc-700">
                            {score.toFixed(1)}%
                          </span>
                        ) : isMid ? (
                          <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-zinc-900 text-zinc-300 border border-zinc-700">
                            {score.toFixed(1)}%
                          </span>
                        ) : (
                          <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold bg-zinc-950 text-zinc-400 border border-zinc-800">
                            {score.toFixed(1)}%
                          </span>
                        )}
                      </td>

                      <td className="px-6 py-4">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {item.agent_trace && item.agent_trace.length > 0 ? (
                            item.agent_trace.map((agent, i) => {
                              const latObj = item.agent_latencies?.find((l) => l.agent === agent);
                              const latencyStr = latObj && latObj.latency_ms !== undefined ? ` (${latObj.latency_ms}ms)` : "";
                              return (
                                <React.Fragment key={i}>
                                  <span
                                    className={`inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-mono border ${getAgentColor(
                                      agent
                                    )}`}
                                  >
                                    {agent}{latencyStr}
                                  </span>
                                  {i < item.agent_trace.length - 1 && (
                                    <span className="text-zinc-600 text-xs">→</span>
                                  )}
                                </React.Fragment>
                              );
                            })
                          ) : (
                            <span className="text-xs text-zinc-500">No trace</span>
                          )}
                        </div>
                      </td>

                      <td className="px-6 py-4 text-zinc-400 text-xs whitespace-nowrap">
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Synthesized Operations Reports ── */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              📊 Synthesized Operations Reports
            </h2>
            <p className="text-xs text-zinc-400 mt-1">
              Shift/Weekly executive summaries synthesized from query telemetry and compliance flags.
            </p>
          </div>
          <button
            onClick={generateNewReport}
            disabled={generatingReport}
            className="px-4 py-2 rounded-xl bg-white hover:bg-zinc-200 disabled:opacity-50 text-black font-semibold text-xs transition duration-150 active:scale-95 shadow-md"
          >
            {generatingReport ? "Synthesizing Report..." : "+ Generate New Report"}
          </button>
        </div>

        {loadingReports ? (
          <div className="text-center text-zinc-400 text-xs py-4">Loading reports...</div>
        ) : reports.length === 0 ? (
          <div className="text-center text-zinc-400 text-xs py-6 border border-dashed border-zinc-800 rounded-xl bg-zinc-950">
            No executive reports generated yet. Click Generate above to synthesize a report.
          </div>
        ) : (
          <div className="space-y-4">
            {reports.map((rep) => (
              <div
                key={rep.id}
                className="p-4 rounded-xl bg-zinc-950 border border-zinc-800 flex flex-col md:flex-row md:items-center justify-between gap-4"
              >
                <div className="space-y-1 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-white">{rep.title}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                      #{rep.id}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-300 line-clamp-3 whitespace-pre-wrap">
                    {rep.summary}
                  </p>
                  <div className="flex items-center gap-4 text-[11px] text-zinc-400 pt-1">
                    <span>Queries: {rep.metrics?.total_queries ?? 0}</span>
                    <span>Avg Conf: {rep.metrics?.avg_confidence ?? 100}%</span>
                    <span>Flags: {rep.metrics?.total_flags ?? 0}</span>
                    <span>Created: {new Date(rep.created_at).toLocaleString()}</span>
                  </div>
                </div>
                <a
                  href={`${API_URL}/api/admin/reports/${rep.id}/download`}
                  download
                  className="px-3.5 py-2 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-white font-medium text-xs text-center border border-zinc-700 transition"
                >
                  Download Report (.pdf)
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
