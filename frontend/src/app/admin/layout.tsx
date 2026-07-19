"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { getToken, decodeToken, isAdminOrManagerToken, hasRolePermission, clearToken } from "@/lib/auth";

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [authorized, setAuthorized] = useState(false);
  const [checking, setChecking] = useState(true);
  const [userRole, setUserRole] = useState<string>("");

  useEffect(() => {
    const token = getToken();
    const payload = token ? decodeToken(token) : null;
    if (!token || !payload) {
      router.push("/login");
    } else if (!isAdminOrManagerToken(token)) {
      router.push("/");
    } else {
      setUserRole(payload.role || "");
      setAuthorized(true);
    }
    setChecking(false);
  }, [router]);

  const handleLogout = () => {
    clearToken();
    router.push("/login");
  };

  if (checking) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center">
        <div className="flex items-center space-x-3 text-emerald-400">
          <div className="w-6 h-6 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin"></div>
          <span className="font-medium">Verifying access...</span>
        </div>
      </div>
    );
  }

  if (!authorized) {
    return null;
  }

  const isAccessAllowed = hasRolePermission(pathname, userRole);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Header / Nav */}
      <header className="border-b border-slate-800/80 bg-slate-900/60 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-8">
            <Link
              href="/"
              className="flex items-center space-x-2.5 group"
            >
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center shadow-lg shadow-emerald-500/20 group-hover:scale-105 transition-transform">
                <span className="text-white font-bold text-sm">EK</span>
              </div>
              <span className="font-semibold text-white tracking-tight">
                Copilot <span className="text-emerald-400 font-mono text-xs uppercase ml-1 px-1.5 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/20">{userRole}</span>
              </span>
            </Link>

            <nav className="flex space-x-1">
              <Link
                href="/admin/dashboard"
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                  pathname === "/admin/dashboard" || pathname === "/admin"
                    ? "bg-slate-800 text-emerald-400 shadow-sm border border-slate-700/60"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/40"
                }`}
              >
                Dashboard Overview
              </Link>
              {userRole === "admin" && (
                <Link
                  href="/admin/documents"
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                    pathname === "/admin/documents"
                      ? "bg-slate-800 text-emerald-400 shadow-sm border border-slate-700/60"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/40"
                  }`}
                >
                  Document Management
                </Link>
              )}
              {userRole === "admin" && (
                <Link
                  href="/admin/users"
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                    pathname === "/admin/users"
                      ? "bg-slate-800 text-emerald-400 shadow-sm border border-slate-700/60"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/40"
                  }`}
                >
                  User Management
                </Link>
              )}
              <Link
                href="/admin/monitor"
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                  pathname === "/admin/monitor"
                    ? "bg-slate-800 text-emerald-400 shadow-sm border border-slate-700/60"
                    : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/40"
                }`}
              >
                Agent Monitor
              </Link>
            </nav>
          </div>

          <div className="flex items-center space-x-3">
            <Link
              href="/"
              className="px-3 py-1.5 text-xs font-medium text-slate-400 hover:text-slate-200 bg-slate-900 border border-slate-800 rounded-md hover:border-slate-700 transition"
            >
              ← Back to Chat
            </Link>
            <button
              onClick={handleLogout}
              className="px-3 py-1.5 text-xs font-medium text-rose-400 hover:text-rose-300 bg-rose-950/40 border border-rose-900/50 rounded-md hover:border-rose-800 transition"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {!isAccessAllowed ? (
          <div className="p-8 rounded-xl bg-slate-900/60 border border-slate-800 text-center max-w-md mx-auto my-12 shadow-xl">
            <div className="w-12 h-12 rounded-full bg-rose-500/10 text-rose-400 flex items-center justify-center mx-auto mb-4 border border-rose-500/20 text-xl font-bold">
              🚫
            </div>
            <h2 className="text-lg font-semibold text-white mb-2">Access Restricted</h2>
            <p className="text-sm text-slate-400 mb-6">
              Your role (<span className="font-mono text-emerald-400">{userRole}</span>) does not have permission to access this management section. Only <span className="font-mono text-amber-400">admin</span> users can view or modify these settings.
            </p>
            <Link
              href="/admin/dashboard"
              className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-sm font-medium transition inline-block shadow-lg shadow-emerald-600/20"
            >
              Return to Dashboard
            </Link>
          </div>
        ) : (
          children
        )}
      </main>
    </div>
  );
}
