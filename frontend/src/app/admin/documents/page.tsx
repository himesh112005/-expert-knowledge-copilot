"use client";

import React, { useState, useEffect, useRef, FormEvent } from "react";
import { getToken } from "@/lib/auth";

interface DocumentItem {
  id: number;
  filename: string;
  status: string;
  category?: string | null;
  uploaded_at: string;
  uploaded_by?: number | null;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function DocumentManagementPage() {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedCategory, setSelectedCategory] = useState("general");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [reprocessingId, setReprocessingId] = useState<number | null>(null);

  const fetchDocuments = async () => {
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/documents`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        throw new Error(`Failed to fetch documents (${res.status})`);
      }
      const data = await res.json();
      setDocuments(data);
    } catch (err: any) {
      setError(err.message || "Could not load documents");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDocuments();
  }, []);

  // Poll every 3 seconds if any document is processing/pending
  useEffect(() => {
    const hasProcessing = documents.some(
      (d) => d.status === "processing" || d.status === "pending"
    );
    if (!hasProcessing) return;

    const interval = setInterval(() => {
      fetchDocuments();
    }, 3000);

    return () => clearInterval(interval);
  }, [documents]);

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!fileInputRef.current?.files?.[0]) return;

    const file = fileInputRef.current.files[0];
    const formData = new FormData();
    formData.append("file", file);
    formData.append("category", selectedCategory);

    setUploading(true);
    setError(null);
    const token = getToken();

    try {
      const res = await fetch(`${API_URL}/api/upload`, {
        method: "POST",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: formData,
      });

      if (res.status === 409) {
        let warnMsg = "A document with this name already exists — replace it?";
        try {
          const errJson = await res.json();
          if (errJson.detail) warnMsg = errJson.detail;
        } catch {}
        if (window.confirm(warnMsg)) {
          formData.append("replace", "true");
          const replaceRes = await fetch(`${API_URL}/api/upload`, {
            method: "POST",
            headers: {
              ...(token ? { Authorization: `Bearer ${token}` } : {}),
            },
            body: formData,
          });
          if (!replaceRes.ok) {
            const errText = await replaceRes.text();
            throw new Error(`Replacement upload failed: ${errText}`);
          }
          if (fileInputRef.current) {
            fileInputRef.current.value = "";
          }
          await fetchDocuments();
          return;
        } else {
          return;
        }
      }

      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`Upload failed: ${errText}`);
      }

      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await fetchDocuments();
    } catch (err: any) {
      setError(err.message || "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleReprocess = async (docId: number) => {
    if (!window.confirm("Reprocess this document? Old ChromaDB embeddings will be deleted and re-indexed.")) {
      return;
    }
    setReprocessingId(docId);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/documents/${docId}/reprocess`, {
        method: "PATCH",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        const errText = await res.text();
        throw new Error(`Failed to reprocess: ${errText}`);
      }
      await fetchDocuments();
    } catch (err: any) {
      alert(err.message || "Failed to reprocess");
    } finally {
      setReprocessingId(null);
    }
  };

  const handleDelete = async (docId: number) => {
    if (!window.confirm("Delete this document and remove all ChromaDB chunks?")) {
      return;
    }
    setDeletingId(docId);
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/documents/${docId}`, {
        method: "DELETE",
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        throw new Error("Failed to delete document");
      }
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err: any) {
      alert(err.message || "Failed to delete");
    } finally {
      setDeletingId(null);
    }
  };


  // Stats
  const totalCount = documents.length;
  const processedCount = documents.filter(
    (d) => d.status === "processed" || d.status === "indexed"
  ).length;
  const processingCount = documents.filter(
    (d) => d.status === "processing" || d.status === "pending"
  ).length;
  const failedCount = documents.filter((d) => d.status === "failed").length;

  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Title & Stats Grid */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Document Management
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Upload, inspect, and delete knowledge base files indexed in PostgreSQL and ChromaDB.
          </p>
        </div>

        <div className="grid grid-cols-4 gap-3">
          <div className="bg-slate-900/80 border border-slate-800/80 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-slate-400 block">Total</span>
            <span className="text-lg font-bold text-white">{totalCount}</span>
          </div>
          <div className="bg-slate-900/80 border border-emerald-500/20 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-emerald-400 block">Indexed</span>
            <span className="text-lg font-bold text-emerald-300">{processedCount}</span>
          </div>
          <div className="bg-slate-900/80 border border-amber-500/20 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-amber-400 block">Processing</span>
            <span className="text-lg font-bold text-amber-300">{processingCount}</span>
          </div>
          <div className="bg-slate-900/80 border border-rose-500/20 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-rose-400 block">Failed</span>
            <span className="text-lg font-bold text-rose-300">{failedCount}</span>
          </div>
        </div>
      </div>

      {error && (
        <div className="bg-rose-950/40 border border-rose-500/40 rounded-xl p-4 text-rose-300 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button
            onClick={() => setError(null)}
            className="text-rose-400 hover:text-rose-200 text-xs font-medium"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Upload Box */}
      <div className="bg-gradient-to-b from-slate-900/90 to-slate-900/50 border border-slate-800/80 rounded-2xl p-6 shadow-xl backdrop-blur-sm">
        <h2 className="text-base font-semibold text-white mb-4 flex items-center space-x-2">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
          <span>Ingest New Document</span>
        </h2>
        <form onSubmit={handleUpload} className="flex flex-col sm:flex-row gap-4 items-center">
          <div className="flex-1 w-full">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.txt,.csv"
              required
              className="w-full text-sm text-slate-300 file:mr-4 file:py-2.5 file:px-4 file:rounded-xl file:border-0 file:text-sm file:font-medium file:bg-slate-800 file:text-emerald-400 hover:file:bg-slate-700/80 transition cursor-pointer bg-slate-950/50 border border-slate-800 rounded-xl"
            />
          </div>

          <div className="w-full sm:w-48">
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm text-slate-200 focus:outline-none focus:border-emerald-500 transition"
            >
              <option value="general">Category: General</option>
              <option value="manual">Category: Manual</option>
              <option value="spec">Category: Spec</option>
              <option value="policy">Category: Policy</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={uploading}
            className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 hover:from-emerald-600 hover:to-teal-700 text-white font-medium text-sm shadow-lg shadow-emerald-500/20 disabled:opacity-50 transition-all flex items-center justify-center space-x-2 shrink-0"
          >
            {uploading ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                <span>Uploading...</span>
              </>
            ) : (
              <span>Upload Document</span>
            )}
          </button>
        </form>
      </div>

      {/* Documents Table */}
      <div className="bg-slate-900/60 border border-slate-800/80 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm">
        <div className="px-6 py-4 border-b border-slate-800/80 flex items-center justify-between">
          <h3 className="font-semibold text-white text-sm">Indexed Documents</h3>
          <button
            onClick={fetchDocuments}
            className="text-xs text-slate-400 hover:text-slate-200 px-2.5 py-1 rounded-lg bg-slate-800/60 hover:bg-slate-800 transition"
          >
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="p-12 text-center text-slate-400 text-sm">
            Loading documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-slate-400 text-sm">No documents uploaded yet.</p>
            <p className="text-slate-500 text-xs mt-1">
              Upload your first PDF, DOCX, or TXT file above to start querying.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-800/80 text-xs font-semibold text-slate-400 uppercase tracking-wider bg-slate-950/40">
                  <th className="px-6 py-3.5">Filename</th>
                  <th className="px-6 py-3.5">Category</th>
                  <th className="px-6 py-3.5">Status</th>
                  <th className="px-6 py-3.5">Uploaded At</th>
                  <th className="px-6 py-3.5">Uploaded By</th>
                  <th className="px-6 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-sm">
                {documents.map((doc) => {
                  const isProcessed =
                    doc.status === "processed" || doc.status === "indexed";
                  const isProcessing =
                    doc.status === "processing" || doc.status === "pending";
                  const isFailed = doc.status === "failed";

                  return (
                    <tr
                      key={doc.id}
                      className="hover:bg-slate-800/30 transition-colors group"
                    >
                      <td className="px-6 py-4 font-medium text-slate-200 flex items-center space-x-2.5">
                        <span className="text-slate-500 font-mono text-xs bg-slate-800 px-2 py-1 rounded">
                          #{doc.id}
                        </span>
                        <span className="truncate max-w-xs">{doc.filename}</span>
                      </td>

                      <td className="px-6 py-4">
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700/60 capitalize">
                          {doc.category || "general"}
                        </span>
                      </td>

                      <td className="px-6 py-4">
                        {isProcessed ? (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-950/50 text-emerald-400 border border-emerald-500/30">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                            <span>Processed</span>
                          </span>
                        ) : isProcessing ? (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-amber-950/50 text-amber-400 border border-amber-500/30 animate-pulse">
                            <span className="w-1.5 h-1.5 rounded-full bg-amber-400"></span>
                            <span>Processing</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-rose-950/50 text-rose-400 border border-rose-500/30">
                            <span className="w-1.5 h-1.5 rounded-full bg-rose-400"></span>
                            <span>{doc.status}</span>
                          </span>
                        )}
                      </td>

                      <td className="px-6 py-4 text-slate-400 text-xs">
                        {new Date(doc.uploaded_at).toLocaleString()}
                      </td>

                      <td className="px-6 py-4 text-slate-400 text-xs">
                        {doc.uploaded_by ? `User #${doc.uploaded_by}` : "System"}
                      </td>

                      <td className="px-6 py-4 text-right space-x-2">
                        <button
                          onClick={() => handleReprocess(doc.id)}
                          disabled={reprocessingId === doc.id || deletingId === doc.id}
                          className="px-3 py-1.5 rounded-lg text-xs font-medium text-blue-400 hover:text-white hover:bg-blue-600/80 border border-blue-900/50 hover:border-transparent transition disabled:opacity-50"
                        >
                          {reprocessingId === doc.id ? "Reprocessing..." : "Reprocess"}
                        </button>
                        <button
                          onClick={() => handleDelete(doc.id)}
                          disabled={deletingId === doc.id || reprocessingId === doc.id}
                          className="px-3 py-1.5 rounded-lg text-xs font-medium text-rose-400 hover:text-white hover:bg-rose-600/80 border border-rose-900/50 hover:border-transparent transition disabled:opacity-50"
                        >
                          {deletingId === doc.id ? "Deleting..." : "Delete"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
