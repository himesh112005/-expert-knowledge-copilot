"use client";

import React, { useState, useEffect } from "react";
import { getToken } from "@/lib/auth";

interface UserItem {
  id: number;
  email: string;
  role: string;
  is_active: boolean;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const ROLES = [
  { value: "admin", label: "Admin", badge: "bg-amber-500/10 text-amber-400 border-amber-500/20" },
  { value: "plant_manager", label: "Plant Manager", badge: "bg-purple-500/10 text-purple-400 border-purple-500/20" },
  { value: "safety_officer", label: "Safety Officer", badge: "bg-blue-500/10 text-blue-400 border-blue-500/20" },
  { value: "technician", label: "Technician", badge: "bg-emerald-500/10 text-emerald-400 border-emerald-500/20" },
  { value: "engineer", label: "Engineer", badge: "bg-teal-500/10 text-teal-400 border-teal-500/20" },
  { value: "viewer", label: "Viewer", badge: "bg-slate-500/10 text-slate-400 border-slate-500/20" },
];

export default function UserManagementPage() {
  const [users, setUsers] = useState<UserItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);

  const fetchUsers = async () => {
    const token = getToken();
    try {
      const res = await fetch(`${API_URL}/api/admin/users`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      });
      if (!res.ok) {
        throw new Error(`Failed to fetch users (${res.status})`);
      }
      const data = await res.json();
      setUsers(data);
    } catch (err: any) {
      setError(err.message || "Could not load users");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  const handleRoleChange = async (userId: number, newRole: string) => {
    const token = getToken();
    setUpdatingId(userId);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/api/admin/users/${userId}/role`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ role: newRole }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `Failed to update role (${res.status})`);
      }
      const updated = await res.json();
      setUsers((prev) => prev.map((u) => (u.id === userId ? { ...u, role: updated.role } : u)));
    } catch (err: any) {
      setError(err.message || "Error updating role");
    } finally {
      setUpdatingId(null);
    }
  };

  const getBadgeClass = (roleStr: string) => {
    const match = ROLES.find((r) => r.value === roleStr);
    return match ? match.badge : "bg-slate-800 text-slate-300 border-slate-700";
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">User & Role Management</h1>
        <p className="text-sm text-slate-400 mt-1">
          Manage system users and assign role permissions across operations, safety, and admin domains.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-lg bg-rose-950/40 border border-rose-900/60 text-rose-300 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-rose-400 hover:text-white text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl overflow-hidden backdrop-blur-sm shadow-xl">
        <div className="p-5 border-b border-slate-800/80 flex items-center justify-between bg-slate-900/40">
          <h2 className="text-base font-semibold text-white flex items-center space-x-2">
            <span>Registered Accounts</span>
            <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 font-mono">
              {users.length}
            </span>
          </h2>
          <button
            onClick={fetchUsers}
            disabled={loading}
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition flex items-center space-x-1.5 border border-slate-700/60"
          >
            <span>Refresh</span>
          </button>
        </div>

        {loading ? (
          <div className="p-12 text-center text-slate-400 flex flex-col items-center justify-center space-y-3">
            <div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div>
            <span className="text-sm font-medium">Loading system users...</span>
          </div>
        ) : users.length === 0 ? (
          <div className="p-12 text-center text-slate-400 text-sm">No registered users found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-slate-300">
              <thead className="bg-slate-950/60 text-slate-400 text-xs uppercase font-semibold border-b border-slate-800/80">
                <tr>
                  <th className="py-3 px-5">ID</th>
                  <th className="py-3 px-5">Email Address</th>
                  <th className="py-3 px-5">Current Role</th>
                  <th className="py-3 px-5">Status</th>
                  <th className="py-3 px-5">Change Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {users.map((user) => (
                  <tr key={user.id} className="hover:bg-slate-800/30 transition">
                    <td className="py-3.5 px-5 font-mono text-slate-400 text-xs">#{user.id}</td>
                    <td className="py-3.5 px-5 font-medium text-white">{user.email}</td>
                    <td className="py-3.5 px-5">
                      <span
                        className={`inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-medium border uppercase tracking-wider ${getBadgeClass(
                          user.role
                        )}`}
                      >
                        {user.role.replace("_", " ")}
                      </span>
                    </td>
                    <td className="py-3.5 px-5">
                      {user.is_active ? (
                        <span className="inline-flex items-center space-x-1.5 text-emerald-400 text-xs">
                          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                          <span>Active</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center space-x-1.5 text-rose-400 text-xs">
                          <span className="w-1.5 h-1.5 rounded-full bg-rose-400"></span>
                          <span>Disabled</span>
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-5">
                      <select
                        value={user.role}
                        disabled={updatingId === user.id}
                        onChange={(e) => handleRoleChange(user.id, e.target.value)}
                        className="bg-slate-950 border border-slate-700 text-slate-200 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-emerald-500 focus:border-emerald-500 transition cursor-pointer disabled:opacity-50"
                      >
                        {ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.label}
                          </option>
                        ))}
                      </select>
                      {updatingId === user.id && (
                        <span className="ml-2 text-xs text-slate-400 animate-pulse">Saving...</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
