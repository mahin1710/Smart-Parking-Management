import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Bell,
  Building2,
  Car,
  CheckCheck,
  Clock,
  CreditCard,
  QrCode,
  Settings,
  ShieldAlert,
  Ticket,
} from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { api } from "@/lib/api";
import { useToast } from "@/components/Toast";
import { Button, Card, EmptyState, ErrorState, Skeleton, StatusBadge } from "@/components/ui";
import type { DashboardStats, GateAccessLog, ParkingLocation, Reservation } from "@/types/api";

interface NotificationItem {
  id: string;
  title: string;
  message: string;
  category: string;
  is_read: boolean;
  email_status: string;
  retry_count: number;
  created_at: string;
}

interface NotificationPrefs {
  in_app_enabled: boolean;
  email_enabled: boolean;
  booking_alerts: boolean;
  payment_alerts: boolean;
  gate_alerts: boolean;
  system_alerts: boolean;
}

export function DashboardPage() {
  const { activeRole, wsConnected, user } = useAuth();
  const { toast } = useToast();
  const qc = useQueryClient();
  const [showPrefs, setShowPrefs] = useState(false);

  const pollInterval = wsConnected ? false : 10_000;
  const isCustomer = activeRole === "CUSTOMER";
  const isGateOrSecurity = activeRole === "GATE_OPERATOR" || activeRole === "SECURITY_STAFF";
  const canViewAnalytics = [
    "PLATFORM_SUPER_ADMIN",
    "PARKING_BUSINESS_OWNER",
    "ORGANIZATION_ADMIN",
    "LOCATION_MANAGER",
    "FINANCE_MANAGER",
  ].includes(activeRole || "") || !!user?.is_super_admin;

  const {
    data: stats,
    isLoading: statsLoading,
    isError: statsError,
    refetch: refetchStats,
  } = useQuery<DashboardStats>({
    queryKey: ["dashboard"],
    enabled: canViewAnalytics,
    queryFn: async () => (await api.get("/analytics/dashboard")).data,
    refetchInterval: pollInterval,
  });

  const { data: gateLogs = [] } = useQuery<GateAccessLog[]>({
    queryKey: ["gate-logs"],
    enabled: !isCustomer && (canViewAnalytics || isGateOrSecurity),
    queryFn: async () => (await api.get("/reservations/gate/logs")).data,
    refetchInterval: pollInterval,
  });

  const { data: reservations = [], isLoading: resLoading } = useQuery<Reservation[]>({
    queryKey: ["reservations"],
    enabled: isCustomer,
    queryFn: async () => (await api.get("/reservations")).data,
    refetchInterval: pollInterval,
  });

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    enabled: isCustomer || isGateOrSecurity,
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const { data: notifications = [] } = useQuery<NotificationItem[]>({
    queryKey: ["notifications"],
    queryFn: async () => (await api.get("/analytics/notifications")).data,
    refetchInterval: pollInterval,
  });

  const { data: prefs } = useQuery<NotificationPrefs>({
    queryKey: ["notification-prefs"],
    enabled: showPrefs,
    queryFn: async () => (await api.get("/analytics/notifications/preferences")).data,
  });

  const markReadMut = useMutation({
    mutationFn: async (id: string) => api.patch(`/analytics/notifications/${id}/read`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAllReadMut = useMutation({
    mutationFn: async () => api.post("/analytics/notifications/read-all"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      toast({ type: "success", title: "All notifications marked as read" });
    },
  });

  const updatePrefMut = useMutation({
    mutationFn: async (patch: Partial<NotificationPrefs>) => api.patch("/analytics/notifications/preferences", patch),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notification-prefs"] });
      toast({ type: "success", title: "Notification preferences updated" });
    },
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const notificationPanel = (
    <Card className="p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-blue-600" />
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Notification Center
            {unreadCount > 0 && (
              <span className="ml-2 rounded-full bg-blue-600 px-2 py-0.5 text-[10px] text-white">{unreadCount}</span>
            )}
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={() => markAllReadMut.mutate()} disabled={unreadCount === 0}>
            <CheckCheck className="h-3.5 w-3.5" />
            Mark All Read
          </Button>
          <Button size="sm" variant="outline" onClick={() => setShowPrefs(!showPrefs)}>
            <Settings className="h-3.5 w-3.5" />
            Preferences
          </Button>
        </div>
      </div>

      {showPrefs && prefs && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 grid grid-cols-2 gap-2 text-xs dark:border-slate-800 dark:bg-slate-950">
          {(
            [
              ["in_app_enabled", "In-App Alerts"],
              ["email_enabled", "Email Notifications"],
              ["booking_alerts", "Booking & Expiry"],
              ["payment_alerts", "Payments & Refunds"],
              ["gate_alerts", "Gate Entry / Exit"],
              ["system_alerts", "Low Slots & Offline IoT"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="flex items-center gap-2 cursor-pointer text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={prefs[key]}
                onChange={(e) => updatePrefMut.mutate({ [key]: e.target.checked })}
                className="rounded border-slate-300"
              />
              <span>{label}</span>
            </label>
          ))}
        </div>
      )}

      {notifications.length === 0 ? (
        <EmptyState title="No notifications yet" description="Booking, payment, gate, and system alerts will appear here." />
      ) : (
        <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto dark:divide-slate-800">
          {notifications.slice(0, 10).map((n) => (
            <div
              key={n.id}
              onClick={() => !n.is_read && markReadMut.mutate(n.id)}
              className={`py-2.5 text-xs cursor-pointer transition ${
                n.is_read ? "opacity-65" : "bg-blue-50/40 px-2.5 rounded-lg dark:bg-blue-950/30"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-900 dark:text-slate-100">{n.title}</span>
                <span className="font-mono text-[10px] text-slate-400">
                  {n.category} • {n.email_status}
                </span>
              </div>
              <p className="mt-0.5 text-slate-600 dark:text-slate-400">{n.message}</p>
            </div>
          ))}
        </div>
      )}
    </Card>
  );

  // 1. Customer Dashboard
  if (isCustomer) {
    const activeRes = reservations.filter((r) => ["HELD", "PAYMENT_PENDING", "RESERVED", "OCCUPIED"].includes(r.status));
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              Welcome back, {user?.full_name}
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Find available parking, manage active QR passes, and view your booking history
            </p>
          </div>
          <Link to="/book">
            <Button>
              <Ticket className="h-4 w-4" />
              Book Parking Slot
            </Button>
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <Card className="p-4">
            <div className="text-xs text-slate-500 dark:text-slate-400">Active Bookings</div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
              {resLoading ? <Skeleton className="h-7 w-12" /> : activeRes.length}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 dark:text-slate-400">Total Reservations</div>
            <div className="mt-1 text-2xl font-bold text-slate-900 dark:text-slate-100">
              {resLoading ? <Skeleton className="h-7 w-12" /> : reservations.length}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-xs text-slate-500 dark:text-slate-400">Available Facilities</div>
            <div className="mt-1 text-2xl font-bold text-blue-600">{locations.length}</div>
          </Card>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Your Recent Bookings</h2>
              <Link to="/reservations" className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline">
                View all <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            {resLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : reservations.length === 0 ? (
              <EmptyState title="No bookings yet" description="Book your first parking slot in seconds." />
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {reservations.slice(0, 5).map((r) => (
                  <div key={r.id} className="flex items-center justify-between py-2.5 text-xs">
                    <div>
                      <div className="font-mono font-semibold text-slate-900 dark:text-slate-100">{r.booking_reference}</div>
                      <div className="text-slate-500">{new Date(r.start_time).toLocaleString()}</div>
                    </div>
                    <StatusBadge status={r.status} />
                  </div>
                ))}
              </div>
            )}
          </Card>

          {notificationPanel}
        </div>
      </div>
    );
  }

  // 2. Gate Operator & Security Staff Dashboard
  if (isGateOrSecurity) {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
              {activeRole === "GATE_OPERATOR" ? "Gate Operations Overview" : "Security & Access Monitoring"}
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Live gate events, facility status, and security alerts
            </p>
          </div>
          <Link to="/gate">
            <Button>
              <QrCode className="h-4 w-4" />
              Open Gate Console
            </Button>
          </Link>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card className="p-5 space-y-3">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Recent Gate Activity</h2>
            {gateLogs.length === 0 ? (
              <EmptyState title="No gate events" description="Entry, exit, and manual override logs will stream here." />
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {gateLogs.slice(0, 8).map((log) => (
                  <div key={log.id} className="flex items-center justify-between py-2.5 text-xs">
                    <div>
                      <div className="font-medium text-slate-900 dark:text-slate-100">{log.reason || log.action}</div>
                      <div className="text-slate-500">
                        {log.license_plate || "QR Ticket"} • {new Date(log.created_at).toLocaleTimeString()}
                      </div>
                    </div>
                    <StatusBadge status={log.action} />
                  </div>
                ))}
              </div>
            )}
          </Card>

          {notificationPanel}
        </div>
      </div>
    );
  }

  // 3. Executive / Operations / Finance Dashboard
  if (statsError) {
    return <ErrorState title="Dashboard unavailable" onRetry={() => refetchStats()} />;
  }

  const kpis = [
    {
      label: "Total Slots",
      value: stats ? String(stats.total_slots) : "—",
      sub: stats ? `${stats.total_locations} active locations` : "Loading...",
      icon: Building2,
      color: "text-slate-700 bg-slate-100 dark:bg-slate-800 dark:text-slate-200",
    },
    {
      label: "Available Slots",
      value: stats ? String(stats.available_slots) : "—",
      sub: stats ? `Reserved: ${stats.reserved_slots} • Held: ${stats.held_slots}` : "—",
      icon: Car,
      color: "text-emerald-600 bg-emerald-50 dark:bg-emerald-950/60 dark:text-emerald-400",
    },
    {
      label: "Occupied / Parked",
      value: stats ? `${stats.occupied_slots} (${stats.currently_parked_vehicles})` : "—",
      sub: stats ? `${stats.occupancy_rate_pct}% occupancy` : "—",
      icon: Clock,
      color: "text-rose-600 bg-rose-50 dark:bg-rose-950/60 dark:text-rose-400",
    },
    {
      label: "Today's Reservations",
      value: stats ? String(stats.todays_reservations) : "—",
      sub: stats ? `${stats.active_reservations} active now` : "—",
      icon: Activity,
      color: "text-indigo-600 bg-indigo-50 dark:bg-indigo-950/60 dark:text-indigo-400",
    },
    {
      label: "Today's Revenue",
      value: stats ? `${stats.currency} ${Number(stats.todays_revenue).toLocaleString()}` : "—",
      sub: stats ? `Total: ${stats.currency} ${Number(stats.total_revenue).toLocaleString()}` : "—",
      icon: CreditCard,
      color: "text-blue-600 bg-blue-50 dark:bg-blue-950/60 dark:text-blue-400",
    },
    {
      label: "Entry / Exit Today",
      value: stats ? `${stats.recent_entries_count} / ${stats.recent_exits_count}` : "—",
      sub: stats ? `${stats.online_devices} online IoT devices` : "—",
      icon: ShieldAlert,
      color: "text-amber-600 bg-amber-50 dark:bg-amber-950/60 dark:text-amber-400",
    },
  ];

  const totalForChart = Math.max(stats?.total_slots || 1, 1);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            {activeRole === "FINANCE_MANAGER" ? "Financial & Operations Overview" : "Real-Time Operations Overview"}
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Live parking capacity, revenue, gate activity, and notification center
          </p>
        </div>
        {activeRole === "FINANCE_MANAGER" && (
          <Link to="/payments">
            <Button variant="outline" size="sm">
              Open Finance Ledger →
            </Button>
          </Link>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">{kpi.label}</p>
                  <div className="mt-1.5 text-lg font-bold text-slate-900 dark:text-slate-100">
                    {statsLoading ? <Skeleton className="h-6 w-16" /> : kpi.value}
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{kpi.sub}</p>
                </div>
                <div className={`rounded-lg p-2 ${kpi.color}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Capacity Distribution & Gate Feed</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">Auto-refreshed via WebSockets & Redis Pub/Sub</p>
            </div>
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">{stats?.occupancy_rate_pct ?? 0}% used</span>
          </div>

          {/* Stacked Segmented Bar Chart */}
          <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100 flex dark:bg-slate-800">
            <div
              className="bg-emerald-500 transition-all"
              style={{ width: `${((stats?.available_slots || 0) / totalForChart) * 100}%` }}
              title={`Available: ${stats?.available_slots ?? 0}`}
            />
            <div
              className="bg-amber-400 transition-all"
              style={{ width: `${((stats?.reserved_slots || 0) / totalForChart) * 100}%` }}
              title={`Reserved: ${stats?.reserved_slots ?? 0}`}
            />
            <div
              className="bg-blue-500 transition-all"
              style={{ width: `${((stats?.held_slots || 0) / totalForChart) * 100}%` }}
              title={`Held: ${stats?.held_slots ?? 0}`}
            />
            <div
              className="bg-rose-500 transition-all"
              style={{ width: `${((stats?.occupied_slots || 0) / totalForChart) * 100}%` }}
              title={`Occupied: ${stats?.occupied_slots ?? 0}`}
            />
          </div>

          <div className="flex flex-wrap gap-4 text-[11px] text-slate-600 dark:text-slate-400">
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Available ({stats?.available_slots ?? 0})</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-amber-400" /> Reserved ({stats?.reserved_slots ?? 0})</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-blue-500" /> Held ({stats?.held_slots ?? 0})</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-rose-500" /> Occupied ({stats?.occupied_slots ?? 0})</span>
          </div>

          <div className="border-t border-slate-100 pt-3 dark:border-slate-800">
            {gateLogs.length === 0 ? (
              <p className="text-xs text-slate-500">No gate access events recorded yet.</p>
            ) : (
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {gateLogs.slice(0, 5).map((log) => (
                  <div key={log.id} className="flex items-center justify-between py-2 text-xs">
                    <div>
                      <div className="font-medium text-slate-900 dark:text-slate-100">{log.reason || log.action}</div>
                      <div className="text-slate-500">
                        {log.license_plate || "QR Ticket"} • {new Date(log.created_at).toLocaleTimeString()}
                      </div>
                    </div>
                    <StatusBadge status={log.action} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        {notificationPanel}
      </div>
    </div>
  );
}
