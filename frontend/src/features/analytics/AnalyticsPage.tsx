import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Download, Search } from "lucide-react";
import { api } from "@/lib/api";
import { useToast } from "@/components/Toast";
import { Button, Card, EmptyState, ErrorState, Input, TableSkeleton } from "@/components/ui";

export function AnalyticsPage() {
  const { toast } = useToast();
  const [search, setSearch] = useState("");
  const [actionFilter, setActionFilter] = useState("");

  const {
    data: auditLogs = [],
    isLoading: logsLoading,
    isError: logsError,
    refetch: refetchLogs,
  } = useQuery<any[]>({
    queryKey: ["audit-logs"],
    queryFn: async () => (await api.get("/analytics/audit-logs")).data,
  });

  const { data: finance } = useQuery<any>({
    queryKey: ["finance-dashboard"],
    queryFn: async () => (await api.get("/payments/finance-dashboard")).data,
  });

  const handleExportCsv = async () => {
    try {
      const resp = await api.get("/analytics/revenue-export", { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = "parkflow-revenue-report.csv";
      a.click();
      window.URL.revokeObjectURL(url);
      toast({ type: "success", title: "Revenue CSV exported" });
    } catch {
      toast({ type: "error", title: "Failed to export CSV" });
    }
  };

  const uniqueActions = Array.from(new Set(auditLogs.map((l) => l.action)));
  const filteredLogs = auditLogs.filter((l) => {
    const matchesAction = !actionFilter || l.action === actionFilter;
    const matchesSearch =
      !search.trim() ||
      l.action.toLowerCase().includes(search.toLowerCase()) ||
      l.resource_type.toLowerCase().includes(search.toLowerCase()) ||
      JSON.stringify(l.details_json).toLowerCase().includes(search.toLowerCase());
    return matchesAction && matchesSearch;
  });

  const locRevenues = finance?.location_wise_revenue || [];
  const maxLocRev = Math.max(...locRevenues.map((x: any) => Number(x.revenue) || 0), 1);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Reports, Revenue Charts & Audit Trail
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Location revenue analytics, exportable ledgers, and immutable security audit logs
          </p>
        </div>
        <Button variant="outline" onClick={handleExportCsv}>
          <Download className="h-4 w-4" />
          Export Revenue CSV
        </Button>
      </div>

      {/* Location Revenue Bar Chart */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center gap-2">
          <BarChart3 className="h-4 w-4 text-blue-600" />
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Location-Wise Revenue ({finance?.currency || "BDT"})
          </h2>
        </div>
        {locRevenues.length === 0 ? (
          <p className="text-xs text-slate-500">No verified payment revenue recorded yet.</p>
        ) : (
          <div className="space-y-3">
            {locRevenues.map((loc: any) => {
              const rev = Number(loc.revenue) || 0;
              const pct = Math.max((rev / maxLocRev) * 100, 3);
              return (
                <div key={loc.location_id} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="font-medium text-slate-700 dark:text-slate-300">
                      {loc.location_name} ({loc.transaction_count} txns)
                    </span>
                    <span className="font-semibold text-slate-900 dark:text-slate-100">
                      {finance?.currency || "BDT"} {rev.toLocaleString()}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                    <div className="h-full rounded-full bg-blue-600 transition-all" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Audit Logs with Filtering */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3 dark:border-slate-800">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Security & Operations Audit Logs</h2>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-52">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
              <Input
                placeholder="Filter logs..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-8 py-1.5 text-xs"
              />
            </div>
            <select
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
            >
              <option value="">All Actions</option>
              {uniqueActions.map((act) => (
                <option key={act} value={act}>
                  {act}
                </option>
              ))}
            </select>
          </div>
        </div>

        {logsLoading ? (
          <TableSkeleton rows={5} cols={4} />
        ) : logsError ? (
          <ErrorState onRetry={() => refetchLogs()} />
        ) : filteredLogs.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No matching audit logs" description="Adjust your search or action filter." />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase dark:bg-slate-950 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Resource</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {filteredLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-2.5 text-slate-500 dark:text-slate-400">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-900 dark:text-slate-100">{log.action}</td>
                    <td className="px-4 py-2.5 text-slate-700 dark:text-slate-300">{log.resource_type}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600 dark:text-slate-400">
                      {JSON.stringify(log.details_json)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
