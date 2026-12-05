import { useQuery } from "@tanstack/react-query";
import { Activity, Building2, Car, CreditCard, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { Card, StatusBadge } from "@/components/ui";
import type { DashboardStats, GateAccessLog } from "@/types/api";

export function DashboardPage() {
  const { data: stats, isLoading } = useQuery<DashboardStats>({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/analytics/dashboard")).data,
  });

  const { data: gateLogs = [] } = useQuery<GateAccessLog[]>({
    queryKey: ["gate-logs"],
    queryFn: async () => (await api.get("/reservations/gate/logs")).data,
  });

  const kpis = [
    {
      label: "Total Slots",
      value: stats ? `${stats.occupied_slots} / ${stats.total_slots}` : "—",
      sub: stats ? `${stats.occupancy_rate_pct}% occupied` : "Loading...",
      icon: Car,
      color: "text-blue-600 bg-blue-50",
    },
    {
      label: "Active Bookings",
      value: stats ? String(stats.active_reservations) : "—",
      sub: "Held, Reserved & Occupied",
      icon: Building2,
      color: "text-indigo-600 bg-indigo-50",
    },
    {
      label: "Verified Revenue",
      value: stats ? `${stats.currency} ${Number(stats.total_revenue).toLocaleString()}` : "—",
      sub: "SSLCommerz & Walk-in",
      icon: CreditCard,
      color: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Online IoT Devices",
      value: stats ? String(stats.online_devices) : "—",
      sub: `${stats?.total_locations ?? 0} active locations`,
      icon: Activity,
      color: "text-amber-600 bg-amber-50",
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Operations Overview</h1>
        <p className="text-sm text-slate-500">Real-time parking occupancy, revenue, and gate telemetry</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-5">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-medium text-slate-500">{kpi.label}</p>
                  <p className="mt-2 text-2xl font-bold text-slate-900">
                    {isLoading ? "..." : kpi.value}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">{kpi.sub}</p>
                </div>
                <div className={`rounded-lg p-2.5 ${kpi.color}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="text-base font-semibold text-slate-900">Live Capacity Utilization</h2>
          <p className="text-xs text-slate-500 mb-4">Updated automatically via WebSocket events</p>
          <div className="space-y-3">
            <div className="flex justify-between text-sm font-medium">
              <span className="text-slate-600">Occupancy Rate</span>
              <span className="text-slate-900">{stats?.occupancy_rate_pct ?? 0}%</span>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-blue-600 transition-all duration-500"
                style={{ width: `${Math.min(stats?.occupancy_rate_pct ?? 0, 100)}%` }}
              />
            </div>
            <div className="flex justify-between text-xs text-slate-500 pt-1">
              <span>Vacant: {stats?.vacant_slots ?? 0}</span>
              <span>Occupied: {stats?.occupied_slots ?? 0}</span>
            </div>
          </div>
        </Card>

        <Card className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Recent Gate Activity</h2>
              <p className="text-xs text-slate-500">Auditable entry, exit & manual override log</p>
            </div>
            <ShieldAlert className="h-4 w-4 text-slate-400" />
          </div>
          {gateLogs.length === 0 ? (
            <p className="text-xs text-slate-500">No gate access events recorded yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {gateLogs.slice(0, 6).map((log) => (
                <div key={log.id} className="flex items-center justify-between py-2.5 text-xs">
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
      </div>
    </div>
  );
}
