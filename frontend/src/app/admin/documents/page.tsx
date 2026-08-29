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
          <p className="text-sm text-zinc-400 mt-1">
            Upload, inspect, and delete knowledge base files indexed in PostgreSQL and ChromaDB.
          </p>
        </div>

        <div className="grid grid-cols-4 gap-3">
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">Total</span>
            <span className="text-lg font-bold text-white">{totalCount}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-700 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-300 block">Indexed</span>
            <span className="text-lg font-bold text-white">{processedCount}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">Processing</span>
            <span className="text-lg font-bold text-zinc-300">{processingCount}</span>
          </div>
          <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl px-4 py-2.5 backdrop-blur-sm">
            <span className="text-xs font-medium text-zinc-400 block">Failed</span>
            <span className="text-lg font-bold text-zinc-300">{failedCount}</span>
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

      {/* Upload Box */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl p-6 shadow-xl backdrop-blur-sm">
        <h2 className="text-base font-semibold text-white mb-4 flex items-center space-x-2">
          <span className="w-2 h-2 rounded-full bg-white animate-pulse"></span>
          <span>Ingest New Document</span>
        </h2>
        <form onSubmit={handleUpload} className="flex flex-col sm:flex-row gap-4 items-center">
          <div className="flex-1 w-full">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.docx,.txt,.csv"
              required
              className="w-full text-sm text-zinc-300 file:mr-4 file:py-2.5 file:px-4 file:rounded-xl file:border-0 file:text-sm file:font-semibold file:bg-white file:text-black hover:file:bg-zinc-200 transition cursor-pointer bg-zinc-950 border border-zinc-800 rounded-xl"
            />
          </div>

          <div className="w-full sm:w-48">
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-sm text-zinc-200 focus:outline-none focus:border-zinc-500 transition"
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
            className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-white hover:bg-zinc-200 text-black font-semibold text-sm shadow-md disabled:opacity-50 transition-all flex items-center justify-center space-x-2 shrink-0"
          >
            {uploading ? (
              <>
                <div className="w-4 h-4 border-2 border-black border-t-transparent rounded-full animate-spin"></div>
                <span>Uploading...</span>
              </>
            ) : (
              <span>Upload Document</span>
            )}
          </button>
        </form>
      </div>

      {/* Documents Table */}
      <div className="bg-zinc-900/80 border border-zinc-800 rounded-2xl overflow-hidden shadow-xl backdrop-blur-sm">
        <div className="px-6 py-4 border-b border-zinc-800 flex items-center justify-between">
          <h3 className="font-semibold text-white text-sm">Indexed Documents</h3>
          <button
            onClick={fetchDocuments}
            className="text-xs text-zinc-300 hover:text-white px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 transition"
          >
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="p-12 text-center text-zinc-400 text-sm">
            Loading documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="p-12 text-center">
            <p className="text-zinc-400 text-sm">No documents uploaded yet.</p>
            <p className="text-zinc-500 text-xs mt-1">
              Upload your first PDF, DOCX, or TXT file above to start querying.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase tracking-wider bg-zinc-950/80">
                  <th className="px-6 py-3.5">Filename</th>
                  <th className="px-6 py-3.5">Category</th>
                  <th className="px-6 py-3.5">Status</th>
                  <th className="px-6 py-3.5">Uploaded At</th>
                  <th className="px-6 py-3.5">Uploaded By</th>
                  <th className="px-6 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60 text-sm">
                {documents.map((doc) => {
                  const isProcessed =
                    doc.status === "processed" || doc.status === "indexed";
                  const isProcessing =
                    doc.status === "processing" || doc.status === "pending";
                  const isFailed = doc.status === "failed";

                  return (
                    <tr
                      key={doc.id}
                      className="hover:bg-zinc-800/30 transition-colors group"
                    >
                      <td className="px-6 py-4 font-medium text-zinc-200 flex items-center space-x-2.5">
                        <span className="text-zinc-400 font-mono text-xs bg-zinc-800 px-2 py-1 rounded">
                          #{doc.id}
                        </span>
                        <span className="truncate max-w-xs">{doc.filename}</span>
                      </td>

                      <td className="px-6 py-4">
                        <span className="inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium bg-zinc-800 text-zinc-200 border border-zinc-700 capitalize">
                          {doc.category || "general"}
                        </span>
                      </td>

                      <td className="px-6 py-4">
                        {isProcessed ? (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-zinc-800 text-white border border-zinc-700">
                            <span className="w-1.5 h-1.5 rounded-full bg-white"></span>
                            <span>Processed</span>
                          </span>
                        ) : isProcessing ? (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-zinc-900 text-zinc-300 border border-zinc-700 animate-pulse">
                            <span className="w-1.5 h-1.5 rounded-full bg-zinc-400"></span>
                            <span>Processing</span>
                          </span>
                        ) : (
                          <span className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-zinc-950 text-zinc-400 border border-zinc-800">
                            <span className="w-1.5 h-1.5 rounded-full bg-zinc-500"></span>
                            <span>{doc.status}</span>
                          </span>
                        )}
                      </td>

                      <td className="px-6 py-4 text-zinc-400 text-xs">
                        {new Date(doc.uploaded_at).toLocaleString()}
                      </td>

                      <td className="px-6 py-4 text-zinc-400 text-xs">
                        {doc.uploaded_by ? `User #${doc.uploaded_by}` : "System"}
                      </td>

                      <td className="px-6 py-4 text-right space-x-2">
                        <button
                          onClick={() => handleReprocess(doc.id)}
                          disabled={reprocessingId === doc.id || deletingId === doc.id}
                          className="px-3 py-1.5 rounded-lg text-xs font-medium text-zinc-200 hover:text-white bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 transition disabled:opacity-50"
                        >
                          {reprocessingId === doc.id ? "Reprocessing..." : "Reprocess"}
                        </button>
                        <button
                          onClick={() => handleDelete(doc.id)}
                          disabled={deletingId === doc.id || reprocessingId === doc.id}
                          className="px-3 py-1.5 rounded-lg text-xs font-medium text-zinc-300 hover:text-white bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 transition disabled:opacity-50"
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
