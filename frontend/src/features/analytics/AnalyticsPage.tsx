import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card } from "@/components/ui";

export function AnalyticsPage() {
  const { data: auditLogs = [] } = useQuery<any[]>({
    queryKey: ["audit-logs"],
    queryFn: async () => (await api.get("/analytics/audit-logs")).data,
  });

  const handleExportCsv = async () => {
    const resp = await api.get("/analytics/revenue-export", { responseType: "blob" });
    const url = window.URL.createObjectURL(new Blob([resp.data]));
    const a = document.createElement("a");
    a.href = url;
    a.download = "parkflow-revenue-report.csv";
    a.click();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Reports & Audit Trail</h1>
          <p className="text-sm text-slate-500">Exportable financial ledgers and immutable security audit logs</p>
        </div>
        <Button variant="outline" onClick={handleExportCsv}>
          <Download className="h-4 w-4" />
          Export Revenue CSV
        </Button>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Security & Operations Audit Logs</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {auditLogs.map((log) => (
                <tr key={log.id}>
                  <td className="px-4 py-2.5 text-slate-500">{new Date(log.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">{log.action}</td>
                  <td className="px-4 py-2.5">{log.resource_type}</td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                    {JSON.stringify(log.details_json)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
