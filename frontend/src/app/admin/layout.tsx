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
      <div className="min-h-screen bg-black text-foreground flex items-center justify-center">
        <div className="flex items-center space-x-3 text-zinc-300">
          <div className="w-6 h-6 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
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
    <div className="min-h-screen bg-black text-foreground flex flex-col">
      {/* Top Header / Nav */}
      <header className="border-b border-zinc-800 bg-black/80 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center space-x-8">
            <Link
              href="/"
              className="flex items-center space-x-2.5 group"
            >
              <div className="w-8 h-8 rounded-lg bg-white text-black flex items-center justify-center shadow-md group-hover:scale-105 transition-transform">
                <span className="font-bold text-sm">EK</span>
              </div>
              <span className="font-semibold text-white tracking-tight">
                Copilot <span className="text-zinc-300 font-mono text-xs uppercase ml-1 px-1.5 py-0.5 rounded bg-zinc-800 border border-zinc-700">{userRole}</span>
              </span>
            </Link>

            <nav className="flex space-x-1">
              <Link
                href="/admin/dashboard"
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                  pathname === "/admin/dashboard" || pathname === "/admin"
                    ? "bg-zinc-800 text-white shadow-sm border border-zinc-700"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900"
                }`}
              >
                Dashboard Overview
              </Link>
              {userRole === "admin" && (
                <Link
                  href="/admin/documents"
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                    pathname === "/admin/documents"
                      ? "bg-zinc-800 text-white shadow-sm border border-zinc-700"
                      : "text-zinc-400 hover:text-white hover:bg-zinc-900"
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
                      ? "bg-zinc-800 text-white shadow-sm border border-zinc-700"
                      : "text-zinc-400 hover:text-white hover:bg-zinc-900"
                  }`}
                >
                  User Management
                </Link>
              )}
              <Link
                href="/admin/monitor"
                className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all ${
                  pathname === "/admin/monitor"
                    ? "bg-zinc-800 text-white shadow-sm border border-zinc-700"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900"
                }`}
              >
                Agent Monitor
              </Link>
            </nav>
          </div>

          <div className="flex items-center space-x-3">
            <Link
              href="/"
              className="px-3 py-1.5 text-xs font-medium text-zinc-300 hover:text-white bg-zinc-900 border border-zinc-800 rounded-md hover:border-zinc-700 transition"
            >
              ← Back to Chat
            </Link>
            <button
              onClick={handleLogout}
              className="px-3 py-1.5 text-xs font-medium text-zinc-300 hover:text-white bg-zinc-900 border border-zinc-800 rounded-md hover:bg-zinc-800 transition"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {!isAccessAllowed ? (
          <div className="p-8 rounded-xl bg-zinc-950 border border-zinc-800 text-center max-w-md mx-auto my-12 shadow-xl">
            <div className="w-12 h-12 rounded-full bg-zinc-900 text-white flex items-center justify-center mx-auto mb-4 border border-zinc-700 text-xl font-bold">
              🚫
            </div>
            <h2 className="text-lg font-semibold text-white mb-2">Access Restricted</h2>
            <p className="text-sm text-zinc-400 mb-6">
              Your role (<span className="font-mono text-white">{userRole}</span>) does not have permission to access this management section. Only <span className="font-mono text-zinc-200">admin</span> users can view or modify these settings.
            </p>
            <Link
              href="/admin/dashboard"
              className="px-4 py-2 bg-white hover:bg-zinc-200 text-black rounded-lg text-sm font-semibold transition inline-block shadow-md"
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
