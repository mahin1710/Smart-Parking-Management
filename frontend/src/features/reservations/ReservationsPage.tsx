import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Button, Card, EmptyState, StatusBadge } from "@/components/ui";
import type { Reservation } from "@/types/api";

export function ReservationsPage() {
  const qc = useQueryClient();
  const { data: reservations = [], isLoading } = useQuery<Reservation[]>({
    queryKey: ["reservations"],
    queryFn: async () => (await api.get("/reservations")).data,
  });

  const cancelMut = useMutation({
    mutationFn: async (id: string) => api.post(`/reservations/${id}/cancel`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reservations"] }),
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading reservations...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Reservations</h1>
        <p className="text-sm text-slate-500">Online bookings and walk-in parking sessions</p>
      </div>

      {reservations.length === 0 ? (
        <EmptyState title="No reservations yet" description="Bookings created by customers or gate operators will appear here." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Reference</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Window</th>
                  <th className="px-4 py-3">Amount</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reservations.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-900">
                      {r.booking_reference}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">{r.booking_type}</td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {new Date(r.start_time).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-slate-900">
                      {r.currency} {r.final_amount}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      {["HELD", "PAYMENT_PENDING", "RESERVED"].includes(r.status) && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => cancelMut.mutate(r.id)}
                          disabled={cancelMut.isPending}
                        >
                          Cancel
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
