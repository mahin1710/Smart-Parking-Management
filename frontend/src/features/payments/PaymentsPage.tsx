import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Printer, Receipt, RefreshCw, X } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { api } from "@/lib/api";
import { Button, Card, StatusBadge } from "@/components/ui";
import type { Payment, Refund } from "@/types/api";

interface FinanceDashboardData {
  currency: string;
  daily_revenue: string;
  monthly_revenue: string;
  total_transactions: number;
  successful_payments: number;
  failed_payments: number;
  pending_refunds: number;
  location_wise_revenue: { location_id: string; location_name: string; revenue: string; transaction_count: number }[];
  payment_method_breakdown: { gateway: string; count: number; amount: string }[];
}

interface PaymentReceipt {
  receipt_number: string;
  payment_id: string;
  transaction_id: string;
  booking_reference: string;
  organization_name: string;
  customer_name: string | null;
  customer_email: string | null;
  gateway: string;
  amount: string;
  currency: string;
  status: string;
  verified_at: string | null;
  created_at: string;
}

export function PaymentsPage() {
  const { activeRole } = useAuth();
  const qc = useQueryClient();
  const canApprove = ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "FINANCE_MANAGER"].includes(activeRole || "");
  const canViewFinance = ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER", "FINANCE_MANAGER"].includes(
    activeRole || ""
  );

  const [receipt, setReceipt] = useState<PaymentReceipt | null>(null);
  const [reconcileMsg, setReconcileMsg] = useState<string | null>(null);

  const { data: finance } = useQuery<FinanceDashboardData>({
    queryKey: ["finance-dashboard"],
    enabled: canViewFinance,
    queryFn: async () => (await api.get("/payments/finance-dashboard")).data,
  });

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
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["refunds"] });
      qc.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });

  const decideRefundMut = useMutation({
    mutationFn: async ({ id, approve }: { id: string; approve: boolean }) =>
      api.post(`/payments/refunds/${id}/decide`, { approve }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["refunds"] });
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });

  const reconcileMut = useMutation({
    mutationFn: async () => (await api.post("/payments/reconcile")).data,
    onSuccess: (data) => {
      setReconcileMsg(
        `Reconciled ${data.checked_count} pending payments: ${data.reconciled_succeeded} succeeded, ${data.marked_failed} marked failed.`
      );
      qc.invalidateQueries({ queryKey: ["payments"] });
      qc.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });

  const openReceiptMut = useMutation({
    mutationFn: async (paymentId: string) => (await api.get(`/payments/${paymentId}/receipt`)).data,
    onSuccess: (data: PaymentReceipt) => setReceipt(data),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Payments & Financial Management</h1>
          <p className="text-sm text-slate-500">
            SSLCommerz verified transactions, itemized receipts, reconciliation, and refund approvals
          </p>
        </div>
        {canApprove && (
          <Button variant="outline" onClick={() => reconcileMut.mutate()} disabled={reconcileMut.isPending}>
            <RefreshCw className="h-4 w-4" />
            {reconcileMut.isPending ? "Reconciling..." : "Reconcile Pending Payments"}
          </Button>
        )}
      </div>

      {reconcileMsg && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-800">
          {reconcileMsg}
        </div>
      )}

      {canViewFinance && finance && (
        <>
          <div className="grid gap-3 grid-cols-2 md:grid-cols-3 lg:grid-cols-6">
            <Card className="p-4">
              <div className="text-xs text-slate-500">Daily Revenue</div>
              <div className="mt-1 text-lg font-bold text-slate-900">
                {finance.currency} {finance.daily_revenue}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Monthly Revenue</div>
              <div className="mt-1 text-lg font-bold text-blue-700">
                {finance.currency} {finance.monthly_revenue}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Total Transactions</div>
              <div className="mt-1 text-lg font-bold text-slate-900">{finance.total_transactions}</div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Successful</div>
              <div className="mt-1 text-lg font-bold text-emerald-700">{finance.successful_payments}</div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Failed / Cancelled</div>
              <div className="mt-1 text-lg font-bold text-rose-700">{finance.failed_payments}</div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-slate-500">Pending Refunds</div>
              <div className="mt-1 text-lg font-bold text-amber-700">{finance.pending_refunds}</div>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="overflow-hidden">
              <div className="border-b border-slate-200 px-5 py-3">
                <h2 className="text-sm font-semibold text-slate-900">Location-wise Revenue</h2>
              </div>
              <div className="divide-y divide-slate-100">
                {finance.location_wise_revenue.length === 0 ? (
                  <div className="p-4 text-xs text-slate-500">No location revenue recorded yet.</div>
                ) : (
                  finance.location_wise_revenue.map((item) => (
                    <div key={item.location_id} className="flex items-center justify-between px-5 py-3 text-xs">
                      <div>
                        <div className="font-semibold text-slate-900">{item.location_name}</div>
                        <div className="text-slate-500">{item.transaction_count} transactions</div>
                      </div>
                      <div className="font-bold text-slate-900">
                        {finance.currency} {item.revenue}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>

            <Card className="overflow-hidden">
              <div className="border-b border-slate-200 px-5 py-3">
                <h2 className="text-sm font-semibold text-slate-900">Payment Method Breakdown</h2>
              </div>
              <div className="divide-y divide-slate-100">
                {finance.payment_method_breakdown.length === 0 ? (
                  <div className="p-4 text-xs text-slate-500">No payment method data yet.</div>
                ) : (
                  finance.payment_method_breakdown.map((gw) => (
                    <div key={gw.gateway} className="flex items-center justify-between px-5 py-3 text-xs">
                      <div>
                        <div className="font-semibold text-slate-900">{gw.gateway}</div>
                        <div className="text-slate-500">{gw.count} payments</div>
                      </div>
                      <div className="font-bold text-slate-900">
                        {finance.currency} {gw.amount}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>
          </div>
        </>
      )}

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
                  <td className="px-4 py-3 text-right space-x-2">
                    <Button size="sm" variant="outline" onClick={() => openReceiptMut.mutate(p.id)}>
                      <Receipt className="h-3.5 w-3.5" />
                      Receipt
                    </Button>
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
                <th className="px-4 py-3">Gateway Ref</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Decision</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {refunds.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-semibold">BDT {r.amount}</td>
                  <td className="px-4 py-3 text-slate-600">{r.reason}</td>
                  <td className="px-4 py-3 font-mono text-slate-500">{r.gateway_refund_ref || "—"}</td>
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

      {receipt && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Payment Receipt</h3>
              <button onClick={() => setReceipt(null)} className="text-slate-400 hover:text-slate-700 print:hidden">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Receipt #</span>
                <span className="font-mono font-semibold">{receipt.receipt_number}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Organization</span>
                <span className="font-medium">{receipt.organization_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Booking Ref</span>
                <span className="font-mono">{receipt.booking_reference}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Transaction ID</span>
                <span className="font-mono">{receipt.transaction_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Gateway</span>
                <span>{receipt.gateway}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Customer</span>
                <span>{receipt.customer_name || "—"}</span>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-2 text-sm font-bold text-slate-900">
                <span>Total Paid</span>
                <span>{receipt.currency} {receipt.amount}</span>
              </div>
            </div>
            <Button variant="outline" className="w-full print:hidden" onClick={() => window.print()}>
              <Printer className="h-4 w-4" />
              Print Receipt
            </Button>
          </Card>
        </div>
      )}
    </div>
  );
}
