import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Bell, Building2, Car, CheckCheck, Clock, CreditCard, Settings, ShieldAlert, Wifi, WifiOff } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { api } from "@/lib/api";
import { Button, Card, StatusBadge } from "@/components/ui";
import type { DashboardStats, GateAccessLog } from "@/types/api";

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
  const { wsConnected } = useAuth();
  const qc = useQueryClient();
  const [showPrefs, setShowPrefs] = useState(false);

  // Graceful fallback to API polling when WebSocket is disconnected
  const pollInterval = wsConnected ? false : 10_000;

  const { data: stats, isLoading } = useQuery<DashboardStats>({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/analytics/dashboard")).data,
    refetchInterval: pollInterval,
  });

  const { data: gateLogs = [] } = useQuery<GateAccessLog[]>({
    queryKey: ["gate-logs"],
    queryFn: async () => (await api.get("/reservations/gate/logs")).data,
    refetchInterval: pollInterval,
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
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const updatePrefMut = useMutation({
    mutationFn: async (patch: Partial<NotificationPrefs>) => api.patch("/analytics/notifications/preferences", patch),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notification-prefs"] }),
  });

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const kpis = [
    {
      label: "Total Slots",
      value: stats ? String(stats.total_slots) : "—",
      sub: stats ? `${stats.total_locations} active locations` : "Loading...",
      icon: Building2,
      color: "text-slate-700 bg-slate-100",
    },
    {
      label: "Available Slots",
      value: stats ? String(stats.available_slots) : "—",
      sub: stats ? `Reserved: ${stats.reserved_slots} • Held: ${stats.held_slots}` : "—",
      icon: Car,
      color: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Occupied / Parked",
      value: stats ? `${stats.occupied_slots} (${stats.currently_parked_vehicles})` : "—",
      sub: stats ? `${stats.occupancy_rate_pct}% occupancy` : "—",
      icon: Clock,
      color: "text-rose-600 bg-rose-50",
    },
    {
      label: "Today's Reservations",
      value: stats ? String(stats.todays_reservations) : "—",
      sub: stats ? `${stats.active_reservations} active now` : "—",
      icon: Activity,
      color: "text-indigo-600 bg-indigo-50",
    },
    {
      label: "Today's Revenue",
      value: stats ? `${stats.currency} ${Number(stats.todays_revenue).toLocaleString()}` : "—",
      sub: stats ? `Total: ${stats.currency} ${Number(stats.total_revenue).toLocaleString()}` : "—",
      icon: CreditCard,
      color: "text-blue-600 bg-blue-50",
    },
    {
      label: "Entry / Exit Today",
      value: stats ? `${stats.recent_entries_count} / ${stats.recent_exits_count}` : "—",
      sub: stats ? `${stats.online_devices} online IoT devices` : "—",
      icon: ShieldAlert,
      color: "text-amber-600 bg-amber-50",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Real-Time Operations Dashboard</h1>
          <p className="text-sm text-slate-500">Live parking capacity, revenue, gate activity, and notification center</p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium">
          {wsConnected ? (
            <>
              <Wifi className="h-3.5 w-3.5 text-emerald-600" />
              <span className="text-emerald-700">Live WebSocket Connected</span>
            </>
          ) : (
            <>
              <WifiOff className="h-3.5 w-3.5 text-amber-600" />
              <span className="text-amber-700">Polling Fallback (10s)</span>
            </>
          )}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-medium text-slate-500">{kpi.label}</p>
                  <p className="mt-1.5 text-xl font-bold text-slate-900">{isLoading ? "..." : kpi.value}</p>
                  <p className="mt-1 text-[11px] text-slate-500">{kpi.sub}</p>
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
        <Card className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Live Capacity & Gate Activity</h2>
              <p className="text-xs text-slate-500">Auto-refreshed via Redis Pub/Sub + WebSockets</p>
            </div>
            <ShieldAlert className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mb-5 space-y-2">
            <div className="flex justify-between text-sm font-medium">
              <span className="text-slate-600">Occupancy Rate</span>
              <span className="text-slate-900">{stats?.occupancy_rate_pct ?? 0}%</span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-blue-600 transition-all duration-500"
                style={{ width: `${Math.min(stats?.occupancy_rate_pct ?? 0, 100)}%` }}
              />
            </div>
            <div className="flex justify-between text-xs text-slate-500">
              <span>Available: {stats?.available_slots ?? 0}</span>
              <span>Reserved: {stats?.reserved_slots ?? 0}</span>
              <span>Held: {stats?.held_slots ?? 0}</span>
              <span>Occupied: {stats?.occupied_slots ?? 0}</span>
            </div>
          </div>

          {gateLogs.length === 0 ? (
            <p className="text-xs text-slate-500">No gate access events recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {gateLogs.slice(0, 5).map((log) => (
                <div key={log.id} className="flex items-center justify-between py-2 text-xs">
                  <div>
                    <div className="font-medium text-slate-900">{log.reason || log.action}</div>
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

        <Card className="p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-blue-600" />
              <h2 className="text-base font-semibold text-slate-900">
                Notification Center {unreadCount > 0 && <span className="ml-1 rounded-full bg-blue-600 px-2 py-0.5 text-[11px] text-white">{unreadCount}</span>}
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
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 grid grid-cols-2 gap-2 text-xs">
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
                <label key={key} className="flex items-center gap-2 cursor-pointer">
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
            <p className="text-xs text-slate-500">No notifications yet.</p>
          ) : (
            <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto">
              {notifications.slice(0, 12).map((n) => (
                <div
                  key={n.id}
                  onClick={() => !n.is_read && markReadMut.mutate(n.id)}
                  className={`py-2.5 text-xs cursor-pointer transition ${n.is_read ? "opacity-70" : "bg-blue-50/30 px-2 rounded"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{n.title}</span>
                    <span className="font-mono text-[10px] text-slate-500">
                      {n.category} • Email: {n.email_status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-slate-600">{n.message}</p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
