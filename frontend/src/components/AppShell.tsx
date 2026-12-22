import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Building2,
  Car,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Moon,
  QrCode,
  ShieldCheck,
  Sun,
  Ticket,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { useTheme } from "@/app/ThemeContext";
import { cn } from "@/components/ui";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, roles: "*" },
  { to: "/locations", label: "Locations & Slots", icon: MapPin, roles: "*" },
  {
    to: "/book",
    label: "Book Parking",
    icon: Ticket,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "CUSTOMER"],
  },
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
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "FINANCE_MANAGER", "LOCATION_MANAGER", "GATE_OPERATOR", "CUSTOMER"],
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
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER", "FINANCE_MANAGER"],
  },
  {
    to: "/admin",
    label: "Org & RBAC",
    icon: Building2,
    roles: ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "FINANCE_MANAGER", "SECURITY_STAFF"],
  },
];

export function AppShell() {
  const { user, activeRole, activeOrganizationId, memberships, wsConnected, logout, switchOrganization } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const visibleNav = NAV_ITEMS.filter(
    (item) =>
      item.roles === "*" ||
      user?.is_super_admin ||
      activeRole === "PLATFORM_SUPER_ADMIN" ||
      (activeRole && item.roles.includes(activeRole))
  );

  const renderSidebar = (isMobile: boolean) => {
    const isCompact = !isMobile && collapsed;
    return (
      <div className="flex h-full flex-col border-r border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-3.5 dark:border-slate-800">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-sm font-bold text-white">
              P
            </div>
            {!isCompact && (
              <div className="truncate">
                <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-slate-100">PARKFLOW</div>
                <div className="text-[10px] font-medium text-slate-500 dark:text-slate-400">Smart Parking SaaS</div>
              </div>
            )}
          </div>
          {isMobile ? (
            <button className="text-slate-500 hover:text-slate-900 dark:text-slate-400" onClick={() => setMobileOpen(false)}>
              <X className="h-5 w-5" />
            </button>
          ) : (
            <button
              onClick={() => setCollapsed((c) => !c)}
              className="hidden lg:inline-flex rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
          )}
        </div>

        {!isCompact && memberships.length > 0 && (
          <div className="border-b border-slate-200 px-3.5 py-2.5 dark:border-slate-800">
            <label className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Organization
            </label>
            <select
              value={activeOrganizationId || ""}
              onChange={(e) => switchOrganization(e.target.value)}
              className="w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              {memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>
                  {m.organization_name}
                </option>
              ))}
            </select>
          </div>
        )}

        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setMobileOpen(false)}
                title={isCompact ? item.label : undefined}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                    isCompact && "justify-center px-2",
                    isActive
                      ? "bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!isCompact && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-3 dark:border-slate-800">
          {!isCompact && (
            <div className="mb-2.5 flex items-center gap-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold text-blue-600 dark:bg-slate-800 dark:text-blue-400">
                {user?.full_name.slice(0, 2).toUpperCase()}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-slate-900 dark:text-slate-100">{user?.full_name}</p>
                <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                  {activeRole?.replace(/_/g, " ")}
                </p>
              </div>
            </div>
          )}
          <button
            onClick={logout}
            title="Sign out"
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!isCompact && <span>Sign out</span>}
          </button>
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-slate-950">
      {/* Desktop Collapsible Sidebar */}
      <aside className={cn("hidden shrink-0 transition-all duration-200 lg:block", collapsed ? "w-[68px]" : "w-60")}>
        {renderSidebar(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 shrink-0">{renderSidebar(true)}</div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
              <ShieldCheck className="h-4 w-4 text-blue-600" />
              <span className="hidden sm:inline">Tenant-Isolated Commercial Workspace</span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              title={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium",
                wsConnected
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                  : "border-slate-200 bg-slate-100 text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              )}
            >
              {wsConnected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">{wsConnected ? "Live Sync" : "Polling"}</span>
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="mx-auto max-w-7xl">{<Outlet />}</div>
        </main>
      </div>
    </div>
  );
}
