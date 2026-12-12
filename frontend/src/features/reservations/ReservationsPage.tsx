import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { QrCode, Printer, X } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, EmptyState, StatusBadge } from "@/components/ui";
import type { Reservation } from "@/types/api";

export function ReservationsPage() {
  const qc = useQueryClient();
  const [qrModal, setQrModal] = useState<{ ref: string; payload: string; status: string } | null>(null);
  const [cancelMsg, setCancelMsg] = useState<string | null>(null);

  const { data: reservations = [], isLoading } = useQuery<Reservation[]>({
    queryKey: ["reservations"],
    queryFn: async () => (await api.get("/reservations")).data,
  });

  const cancelMut = useMutation({
    mutationFn: async (id: string) => (await api.post(`/reservations/${id}/cancel`)).data,
    onSuccess: (res: Reservation) => {
      qc.invalidateQueries({ queryKey: ["reservations"] });
      qc.invalidateQueries({ queryKey: ["availability"] });
      setCancelMsg(
        `Reservation ${res.booking_reference} cancelled. Any eligible refund under the organization cancellation policy has been requested.`
      );
    },
  });

  const viewQrMut = useMutation({
    mutationFn: async (r: Reservation) => {
      const data = (await api.get(`/reservations/${r.id}/qr`)).data;
      return { ref: r.booking_reference, payload: data.qr_payload || data.token_prefix, status: data.status };
    },
    onSuccess: (info) => setQrModal(info),
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading reservations...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Booking History & Reservations</h1>
        <p className="text-sm text-slate-500">
          View your bookings, inspect active QR entry tickets, or cancel under the configurable refund policy
        </p>
      </div>

      {cancelMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800">
          {cancelMsg}
        </div>
      )}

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
                  <th className="px-4 py-3">Local Window</th>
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
                      <div>{new Date(r.start_time).toLocaleString()}</div>
                      <div className="text-[11px] text-slate-400">to {new Date(r.end_time).toLocaleString()}</div>
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-slate-900">
                      {r.currency} {r.final_amount}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        {["RESERVED", "OCCUPIED"].includes(r.status) && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => viewQrMut.mutate(r)}
                            disabled={viewQrMut.isPending}
                          >
                            <QrCode className="h-3.5 w-3.5" />
                            QR Ticket
                          </Button>
                        )}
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
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {qrModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-sm p-6 text-center space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900">QR Ticket — {qrModal.ref}</h3>
              <button onClick={() => setQrModal(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex justify-center rounded-xl border border-slate-200 bg-white p-4">
              <QRCodeSVG value={qrModal.payload} size={180} />
            </div>
            <div className="text-xs text-slate-500">
              Ticket Status: <span className="font-semibold text-slate-800">{qrModal.status}</span>
            </div>
            <p className="break-all rounded-lg bg-slate-100 p-2 font-mono text-[11px] text-slate-700">
              {qrModal.payload}
            </p>
            <Button variant="outline" className="w-full print:hidden" onClick={() => window.print()}>
              <Printer className="h-4 w-4" />
              Print QR Ticket
            </Button>
          </Card>
        </div>
      )}
    </div>
  );
}
