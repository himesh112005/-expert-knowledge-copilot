export interface TokenPayload {
  sub?: string;
  role?: string;
  exp?: number;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("ek_token");
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("ek_token", token);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("ek_token");
}

export function decodeToken(token: string): TokenPayload | null {
  try {
    const base64Url = token.split(".")[1];
    if (!base64Url) return null;
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split("")
        .map((c) => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    return JSON.parse(jsonPayload);
  } catch {
    return null;
  }
}

export function isAdminToken(token: string | null): boolean {
  if (!token) return false;
  const payload = decodeToken(token);
  if (!payload || !payload.role) return false;
  if (payload.exp && payload.exp * 1000 < Date.now()) return false;
  return payload.role === "admin";
}

export function isAdminOrManagerToken(token: string | null): boolean {
  if (!token) return false;
  const payload = decodeToken(token);
  if (!payload || !payload.role) return false;
  if (payload.exp && payload.exp * 1000 < Date.now()) return false;
  return ["admin", "plant_manager", "safety_officer"].includes(payload.role);
}

export function hasRolePermission(pathname: string, role?: string): boolean {
  if (!role) return false;
  if (role === "admin") return true;
  if (role === "technician" || role === "viewer") {
    return !pathname.startsWith("/admin");
  }
  if (role === "plant_manager" || role === "safety_officer" || role === "engineer") {
    if (pathname.startsWith("/admin/documents") || pathname.startsWith("/admin/users")) {
      return false;
    }
    return true;
  }
  return false;
}

