import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Building2,
  Car,
  CreditCard,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  QrCode,
  ShieldCheck,
  Ticket,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { cn } from "@/components/ui";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, roles: "*" },
  { to: "/locations", label: "Locations & Slots", icon: MapPin, roles: "*" },
  { to: "/book", label: "Book Parking", icon: Ticket, roles: "*" },
  { to: "/reservations", label: "Reservations", icon: Car, roles: "*" },
  {
    to: "/gate",
    label: "Gate Console",
    icon: QrCode,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER", "GATE_OPERATOR", "SECURITY_STAFF"],
  },
  {
    to: "/payments",
    label: "Payments & Refunds",
    icon: CreditCard,
    roles: "*",
  },
  {
    to: "/hardware",
    label: "Hardware & IoT",
    icon: Activity,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER", "GATE_OPERATOR", "SECURITY_STAFF"],
  },
  {
    to: "/analytics",
    label: "Reports & Audit",
    icon: BarChart3,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER", "FINANCE_MANAGER", "SECURITY_STAFF"],
  },
  {
    to: "/admin",
    label: "Org & RBAC",
    icon: Building2,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN"],
  },
];

export function AppShell() {
  const { user, activeRole, activeOrganizationId, memberships, wsConnected, logout, switchOrganization } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const visibleNav = NAV_ITEMS.filter(
    (item) => item.roles === "*" || (activeRole && item.roles.includes(activeRole))
  );

  const sidebarContent = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-100">
      <div className="flex h-16 items-center justify-between border-b border-slate-800 px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 font-bold text-white">
            P
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white">PARKFLOW</div>
            <div className="text-[10px] font-medium text-slate-400">Smart Parking SaaS</div>
          </div>
        </div>
        <button className="lg:hidden text-slate-400" onClick={() => setMobileOpen(false)}>
          <X className="h-5 w-5" />
        </button>
      </div>

      {memberships.length > 0 && (
        <div className="border-b border-slate-800 px-4 py-3">
          <label className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1">
            Active Organization
          </label>
          <select
            value={activeOrganizationId || ""}
            onChange={(e) => switchOrganization(e.target.value)}
            className="w-full rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-white focus:border-blue-500 focus:outline-none"
          >
            {memberships.map((m) => (
              <option key={m.organization_id} value={m.organization_id}>
                {m.organization_name}
              </option>
            ))}
          </select>
        </div>
      )}

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {visibleNav.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-blue-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                )
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {item.label}
            </NavLink>
          );
        })}
      </nav>

      <div className="border-t border-slate-800 p-4">
        <div className="flex items-center gap-3 mb-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-slate-800 text-xs font-semibold text-blue-400">
            {user?.full_name.slice(0, 2).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">{user?.full_name}</p>
            <p className="truncate text-xs text-slate-400">{activeRole?.replace(/_/g, " ")}</p>
          </div>
        </div>
        <button
          onClick={logout}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 shrink-0">{sidebarContent}</div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <ShieldCheck className="h-4 w-4 text-blue-600" />
              <span>Tenant-Isolated Commercial Workspace</span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
                wsConnected
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-slate-200 bg-slate-100 text-slate-600"
              )}
            >
              {wsConnected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
              {wsConnected ? "Live Sync" : "Connecting"}
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
