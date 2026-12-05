import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/app/AuthContext";
import { api } from "@/lib/api";
import { Button, Card, StatusBadge } from "@/components/ui";
import type { Payment, Refund } from "@/types/api";

export function PaymentsPage() {
  const { activeRole } = useAuth();
  const qc = useQueryClient();
  const canApprove = ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "FINANCE_MANAGER"].includes(activeRole || "");

  const { data: payments = [] } = useQuery<Payment[]>({
    queryKey: ["payments"],
    queryFn: async () => (await api.get("/payments")).data,
  });

  const { data: refunds = [] } = useQuery<Refund[]>({
    queryKey: ["refunds"],
    queryFn: async () => (await api.get("/payments/refunds")).data,
  });

  const requestRefundMut = useMutation({
    mutationFn: async (p: Payment) =>
      api.post("/payments/refunds", {
        payment_id: p.id,
        amount: p.amount,
        reason: "Customer requested refund via dashboard",
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["refunds"] }),
  });

  const decideRefundMut = useMutation({
    mutationFn: async ({ id, approve }: { id: string; approve: boolean }) =>
      api.post(`/payments/refunds/${id}/decide`, { approve }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["refunds"] });
      qc.invalidateQueries({ queryKey: ["payments"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Payments & Refunds</h1>
        <p className="text-sm text-slate-500">SSLCommerz transactions, server-side verification ledger, and refund approvals</p>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Transaction Ledger</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Transaction ID</th>
                <th className="px-4 py-3">Gateway</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-mono font-semibold text-slate-900">{p.transaction_id}</td>
                  <td className="px-4 py-3">{p.gateway}</td>
                  <td className="px-4 py-3 font-semibold">{p.currency} {p.amount}</td>
                  <td className="px-4 py-3"><StatusBadge status={p.status} /></td>
                  <td className="px-4 py-3 text-right">
                    {p.status === "SUCCEEDED" && (
                      <Button size="sm" variant="outline" onClick={() => requestRefundMut.mutate(p)}>
                        Request Refund
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Refund Requests</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Reason</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Decision</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {refunds.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-semibold">BDT {r.amount}</td>
                  <td className="px-4 py-3 text-slate-600">{r.reason}</td>
                  <td className="px-4 py-3"><StatusBadge status={r.status} /></td>
                  <td className="px-4 py-3 text-right space-x-2">
                    {canApprove && r.status === "REQUESTED" && (
                      <>
                        <Button size="sm" onClick={() => decideRefundMut.mutate({ id: r.id, approve: true })}>
                          Approve
                        </Button>
                        <Button size="sm" variant="danger" onClick={() => decideRefundMut.mutate({ id: r.id, approve: false })}>
                          Reject
                        </Button>
                      </>
                    )}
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
