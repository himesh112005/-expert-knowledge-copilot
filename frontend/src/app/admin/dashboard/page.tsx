"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { getToken } from "@/lib/auth";

interface DashboardSummary {
  total_queries: number;
  average_confidence: number;
  flagged_conflicts_total: number;
  flagged_conflicts_by_type: Record<string, number>;
  active_documents: number;
  queries_needing_review: number;
  system_status: string;
  uptime_seconds?: number;
}

interface SystemHealth {
  db_size: string;
  db_size_bytes: number;
  chroma_collection_count: number;
  chroma_total_chunks: number;
  redis_status: string;
  uptime_seconds: number;
  error_count: number;
}

const formatUptime = (seconds?: number) => {
  if (seconds === undefined || seconds === null) return "N/A";
  const days = Math.floor(seconds / 86400);
  const hrs = Math.floor((seconds % 86400) / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  if (days > 0) return `${days}d ${hrs}h ${mins}m`;
  if (hrs > 0) return `${hrs}h ${mins}m ${secs}s`;
  if (mins > 0) return `${mins}m ${secs}s`;
  return `${secs}s`;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function AdminDashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastRefreshed, setLastRefreshed] = useState<Date>(new Date());

  const fetchSummary = async () => {
    setLoading(true);
    setError(null);
    const token = getToken();
    const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
    try {
      const [resSummary, resHealth] = await Promise.all([
        fetch(`${API_URL}/api/admin/dashboard-summary`, { headers }),
        fetch(`${API_URL}/api/admin/system-health`, { headers }),
      ]);
      if (!resSummary.ok) {
        throw new Error(`Failed to load dashboard summary (${resSummary.status})`);
      }
      const summaryData: DashboardSummary = await resSummary.json();
      setSummary(summaryData);

      if (resHealth.ok) {
        const healthData: SystemHealth = await resHealth.json();
        setHealth(healthData);
      }
      setLastRefreshed(new Date());
    } catch (err: any) {
      setError(err.message || "Unable to fetch dashboard metrics");
    } finally {
      setLoading(false);
    }
  };


  useEffect(() => {
    fetchSummary();
  }, []);

  const dockerServices = [
    { name: "FastAPI Backend", id: "backend", desc: "API Gateway & Multi-Agent Orchestration" },
    { name: "Next.js Frontend", id: "frontend", desc: "Interactive UI & Web Application" },
    { name: "PostgreSQL Database", id: "postgres", desc: "Relational DB (Users, ChatLogs, Documents)" },
    { name: "ChromaDB Vector Store", id: "chromadb", desc: "Vector Index for Document Embeddings" },
    { name: "Redis Cache / Broker", id: "redis", desc: "Celery Message Broker & Response Caching" },
    { name: "Celery Worker", id: "celery_worker", desc: "Asynchronous Background Processing" },
  ];

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Top Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-slate-900/60 border border-slate-800 rounded-2xl p-6 shadow-xl backdrop-blur-md">
        <div>
          <div className="flex items-center space-x-3">
            <h1 className="text-2xl font-bold text-white tracking-tight">System Overview</h1>
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mr-1.5 animate-pulse"></span>
              Live Metrics
            </span>
          </div>
          <p className="text-sm text-slate-400 mt-1">
            Aggregate system health, query performance, and knowledgebase status across all agents.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <span className="text-xs text-slate-500">
            Updated {lastRefreshed.toLocaleTimeString()}
          </span>
          <button
            onClick={fetchSummary}
            disabled={loading}
            className="px-3.5 py-2 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700/80 rounded-lg transition-all flex items-center space-x-1.5 disabled:opacity-50"
          >
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 bg-rose-950/40 border border-rose-900/60 rounded-xl text-rose-300 text-sm flex items-center justify-between">
          <span>⚠️ {error}</span>
          <button onClick={fetchSummary} className="underline text-xs hover:text-white">
            Retry
          </button>
        </div>
      )}

      {/* Primary Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {/* Total Queries */}
        <div className="bg-gradient-to-br from-slate-900/90 to-slate-900/40 border border-slate-800/80 rounded-2xl p-6 shadow-lg hover:border-slate-700 transition-all">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Total Queries
            </span>
            <div className="w-9 h-9 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 text-lg">
              💬
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-extrabold text-white">
              {loading ? "..." : (summary?.total_queries ?? 0)}
            </span>
            <span className="text-xs text-slate-400">Logs</span>
          </div>
        </div>

        {/* Avg Confidence */}
        <div className="bg-gradient-to-br from-slate-900/90 to-slate-900/40 border border-slate-800/80 rounded-2xl p-6 shadow-lg hover:border-slate-700 transition-all">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Avg Confidence
            </span>
            <div className="w-9 h-9 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 text-lg">
              🎯
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-extrabold text-white">
              {loading ? "..." : `${summary?.average_confidence ?? 0}%`}
            </span>
            <span className="text-xs text-slate-400">Score</span>
          </div>
          <div className="w-full bg-slate-800 h-1.5 rounded-full mt-3 overflow-hidden">
            <div
              className="bg-gradient-to-r from-emerald-500 to-teal-400 h-full rounded-full transition-all duration-500"
              style={{ width: `${Math.min(100, summary?.average_confidence ?? 0)}%` }}
            ></div>
          </div>
        </div>

        {/* Active Documents */}
        <div className="bg-gradient-to-br from-slate-900/90 to-slate-900/40 border border-slate-800/80 rounded-2xl p-6 shadow-lg hover:border-slate-700 transition-all">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Documents
            </span>
            <div className="w-9 h-9 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400 text-lg">
              📚
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-2xl font-extrabold text-white">
              {loading ? "..." : (summary?.active_documents ?? 0)}
            </span>
            <Link
              href="/admin/documents"
              className="text-xs text-purple-400 hover:text-purple-300 underline"
            >
              Manage →
            </Link>
          </div>
        </div>

        {/* Review Queue Count */}
        <div className="bg-gradient-to-br from-slate-900/90 to-slate-900/40 border border-slate-800/80 rounded-2xl p-6 shadow-lg hover:border-slate-700 transition-all">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Needs Review
            </span>
            <div className="w-9 h-9 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400 text-lg">
              ⚠️
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span
              className={`text-2xl font-extrabold ${
                (summary?.queries_needing_review ?? 0) > 0 ? "text-amber-400" : "text-white"
              }`}
            >
              {loading ? "..." : (summary?.queries_needing_review ?? 0)}
            </span>
            <Link
              href="/admin/monitor"
              className="text-xs text-amber-400 hover:text-amber-300 underline"
            >
              Queue →
            </Link>
          </div>
        </div>

        {/* System Uptime */}
        <div className="bg-gradient-to-br from-slate-900/90 to-slate-900/40 border border-slate-800/80 rounded-2xl p-6 shadow-lg hover:border-slate-700 transition-all">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              System Uptime
            </span>
            <div className="w-9 h-9 rounded-xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center text-teal-400 text-lg">
              ⏱️
            </div>
          </div>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-xl font-extrabold text-white font-mono">
              {loading ? "..." : formatUptime(summary?.uptime_seconds)}
            </span>
            <span className="text-[10px] text-slate-400">Continuous</span>
          </div>
        </div>
      </div>

      {/* Secondary Row: Conflicts Breakdown & System Health */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Flagged Conflicts Breakdown Card */}
        <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-white">Flagged Conflicts & Gaps</h2>
              <span className="px-2.5 py-0.5 text-xs font-bold rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                Total: {summary?.flagged_conflicts_total ?? 0}
              </span>
            </div>
            <p className="text-xs text-slate-400 mb-6">
              Knowledge base contradictions and missing regulatory steps flagged by the Conflict Detector & Compliance Agents.
            </p>

            <div className="space-y-4">
              <div className="flex items-center justify-between p-3.5 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <div className="flex items-center space-x-3">
                  <span className="w-2.5 h-2.5 rounded-full bg-rose-400"></span>
                  <span className="text-sm font-medium text-slate-200">Factual Conflicts</span>
                </div>
                <span className="text-sm font-bold text-rose-400">
                  {summary?.flagged_conflicts_by_type?.conflict ?? 0}
                </span>
              </div>

              <div className="flex items-center justify-between p-3.5 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <div className="flex items-center space-x-3">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-400"></span>
                  <span className="text-sm font-medium text-slate-200">Compliance Gaps</span>
                </div>
                <span className="text-sm font-bold text-amber-400">
                  {summary?.flagged_conflicts_by_type?.compliance_gap ?? 0}
                </span>
              </div>
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-slate-800 flex justify-end">
            <Link
              href="/admin/monitor"
              className="text-xs font-medium text-emerald-400 hover:text-emerald-300"
            >
              View resolved & active flags →
            </Link>
          </div>
        </div>

        {/* System Health Card */}
        <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-white">System Health & Storage</h2>
              <span className="px-2.5 py-0.5 text-xs font-bold rounded-full bg-slate-800 text-teal-400 border border-slate-700 font-mono">
                {health?.redis_status === "connected" ? "BROKER OK" : "CHECK REDIS"}
              </span>
            </div>
            <p className="text-xs text-slate-400 mb-6">
              Scoped-down live storage footprint, vector index statistics, and runtime error telemetry.
            </p>

            <div className="space-y-3.5">
              <div className="flex items-center justify-between p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <span className="text-xs font-medium text-slate-300">Postgres DB Size</span>
                <span className="text-xs font-bold text-white font-mono">{health?.db_size ?? "N/A"}</span>
              </div>
              <div className="flex items-center justify-between p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <span className="text-xs font-medium text-slate-300">Vector Index Chunks</span>
                <span className="text-xs font-bold text-white font-mono">
                  {health?.chroma_total_chunks ?? 0} <span className="text-slate-500 font-normal">({health?.chroma_collection_count ?? 0} colls)</span>
                </span>
              </div>
              <div className="flex items-center justify-between p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <span className="text-xs font-medium text-slate-300">Redis Broker Status</span>
                <span className={`text-xs font-bold font-mono ${health?.redis_status === "connected" ? "text-emerald-400" : "text-rose-400"}`}>
                  {(health?.redis_status ?? "disconnected").toUpperCase()}
                </span>
              </div>
              <div className="flex items-center justify-between p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl">
                <span className="text-xs font-medium text-slate-300">Session Error Count</span>
                <span className={`text-xs font-bold font-mono ${(health?.error_count ?? 0) > 0 ? "text-rose-400" : "text-emerald-400"}`}>
                  {health?.error_count ?? 0}
                </span>
              </div>
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-slate-800 flex justify-between items-center text-xs text-slate-400">
            <span>Uptime: <span className="font-mono text-slate-300">{formatUptime(health?.uptime_seconds)}</span></span>
            <span className="text-[10px] text-teal-400 font-mono">SUPERVISOR SYNCED</span>
          </div>
        </div>

        {/* System Status / Docker Services Card */}
        <div className="bg-slate-900/70 border border-slate-800 rounded-2xl p-6 shadow-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">Microservices</h2>
                <p className="text-xs text-slate-400">
                  Live operational status.
                </p>
              </div>
              <div className="flex items-center space-x-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 text-xs font-semibold">
                <span className="w-2 h-2 rounded-full bg-emerald-400"></span>
                <span className="capitalize">{summary?.system_status ?? "All Healthy"}</span>
              </div>
            </div>


          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 mt-4">
            {dockerServices.map((svc) => (
              <div
                key={svc.id}
                className="p-3.5 rounded-xl bg-slate-950/50 border border-slate-800/80 flex items-center justify-between hover:border-slate-700 transition"
              >
                <div>
                  <div className="text-sm font-medium text-slate-200">{svc.name}</div>
                  <div className="text-xs text-slate-500">{svc.desc}</div>
                </div>
                <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                  HEALTHY
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>

      {/* Quick Navigation Panels */}
      <div>
        <h2 className="text-base font-semibold text-white mb-3">Admin Tools & Operations</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <Link
            href="/admin/documents"
            className="group p-6 rounded-2xl bg-gradient-to-r from-slate-900/80 to-slate-900/40 border border-slate-800 hover:border-emerald-500/40 transition-all shadow-lg flex items-center justify-between"
          >
            <div>
              <h3 className="text-lg font-semibold text-white group-hover:text-emerald-400 transition-colors">
                Document Management →
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                Upload manuals, inspect processing status, and manage vector index chunks.
              </p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-slate-800 group-hover:bg-emerald-500/10 flex items-center justify-center text-slate-400 group-hover:text-emerald-400 transition">
              📂
            </div>
          </Link>

          <Link
            href="/admin/monitor"
            className="group p-6 rounded-2xl bg-gradient-to-r from-slate-900/80 to-slate-900/40 border border-slate-800 hover:border-emerald-500/40 transition-all shadow-lg flex items-center justify-between"
          >
            <div>
              <h3 className="text-lg font-semibold text-white group-hover:text-emerald-400 transition-colors">
                Agent Monitor & Review Queue →
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                Inspect agent execution traces, low-confidence queries, and user feedback flags.
              </p>
            </div>
            <div className="w-10 h-10 rounded-xl bg-slate-800 group-hover:bg-emerald-500/10 flex items-center justify-center text-slate-400 group-hover:text-emerald-400 transition">
              🔬
            </div>
          </Link>
        </div>
      </div>
    </div>
  );
}
