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
  { value: "admin", label: "Admin", badge: "bg-zinc-800 text-white border-zinc-600" },
  { value: "plant_manager", label: "Plant Manager", badge: "bg-zinc-800 text-zinc-200 border-zinc-700" },
  { value: "safety_officer", label: "Safety Officer", badge: "bg-zinc-800 text-zinc-200 border-zinc-700" },
  { value: "technician", label: "Technician", badge: "bg-zinc-800 text-zinc-200 border-zinc-700" },
  { value: "engineer", label: "Engineer", badge: "bg-zinc-800 text-zinc-200 border-zinc-700" },
  { value: "viewer", label: "Viewer", badge: "bg-zinc-900 text-zinc-400 border-zinc-800" },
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
    return match ? match.badge : "bg-zinc-800 text-zinc-300 border-zinc-700";
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white tracking-tight">User & Role Management</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Manage system users and assign role permissions across operations, safety, and admin domains.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-lg bg-zinc-900 border border-zinc-700 text-zinc-200 text-sm flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-zinc-400 hover:text-white text-xs underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="bg-zinc-900/80 border border-zinc-800 rounded-xl overflow-hidden backdrop-blur-sm shadow-xl">
        <div className="p-5 border-b border-zinc-800 flex items-center justify-between bg-zinc-950/60">
          <h2 className="text-base font-semibold text-white flex items-center space-x-2">
            <span>Registered Accounts</span>
            <span className="text-xs px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-200 font-mono">
              {users.length}
            </span>
          </h2>
          <button
            onClick={fetchUsers}
            disabled={loading}
            className="text-xs px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-white transition flex items-center space-x-1.5 border border-zinc-700"
          >
            <span>Refresh</span>
          </button>
        </div>

        {loading ? (
          <div className="p-12 text-center text-zinc-400 flex flex-col items-center justify-center space-y-3">
            <div className="w-6 h-6 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
            <span className="text-sm font-medium">Loading system users...</span>
          </div>
        ) : users.length === 0 ? (
          <div className="p-12 text-center text-zinc-400 text-sm">No registered users found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-zinc-300">
              <thead className="bg-zinc-950/80 text-zinc-400 text-xs uppercase font-semibold border-b border-zinc-800">
                <tr>
                  <th className="py-3 px-5">ID</th>
                  <th className="py-3 px-5">Email Address</th>
                  <th className="py-3 px-5">Current Role</th>
                  <th className="py-3 px-5">Status</th>
                  <th className="py-3 px-5">Change Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60">
                {users.map((user) => (
                  <tr key={user.id} className="hover:bg-zinc-800/30 transition">
                    <td className="py-3.5 px-5 font-mono text-zinc-400 text-xs">#{user.id}</td>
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
                        <span className="inline-flex items-center space-x-1.5 text-white text-xs">
                          <span className="w-1.5 h-1.5 rounded-full bg-white animate-pulse"></span>
                          <span>Active</span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center space-x-1.5 text-zinc-500 text-xs">
                          <span className="w-1.5 h-1.5 rounded-full bg-zinc-600"></span>
                          <span>Disabled</span>
                        </span>
                      )}
                    </td>
                    <td className="py-3.5 px-5">
                      <select
                        value={user.role}
                        disabled={updatingId === user.id}
                        onChange={(e) => handleRoleChange(user.id, e.target.value)}
                        className="bg-zinc-950 border border-zinc-700 text-zinc-200 text-xs rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-zinc-400 focus:border-zinc-400 transition cursor-pointer disabled:opacity-50"
                      >
                        {ROLES.map((r) => (
                          <option key={r.value} value={r.value}>
                            {r.label}
                          </option>
                        ))}
                      </select>
                      {updatingId === user.id && (
                        <span className="ml-2 text-xs text-zinc-400 animate-pulse">Saving...</span>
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
