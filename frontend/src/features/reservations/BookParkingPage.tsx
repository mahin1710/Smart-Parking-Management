import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { CheckCircle2, Clock, CreditCard } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, Input, Select, StatusBadge } from "@/components/ui";
import type { ParkingLocation, ParkingSlot, Reservation } from "@/types/api";

export function BookParkingPage() {
  const qc = useQueryClient();
  const [locationId, setLocationId] = useState("");
  const [slotType, setSlotType] = useState("");
  const [hours, setHours] = useState(2);
  const [heldReservation, setHeldReservation] = useState<Reservation | null>(null);
  const [paymentData, setPaymentData] = useState<any>(null);
  const [confirmedQr, setConfirmedQr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const activeLocId = locationId || locations[0]?.id || "";
  const startIso = new Date(Date.now() + 5 * 60 * 1000).toISOString();
  const endIso = new Date(Date.now() + (hours * 60 + 5) * 60 * 1000).toISOString();

  const { data: availableSlots = [], isFetching } = useQuery<ParkingSlot[]>({
    queryKey: ["availability", activeLocId, slotType, hours],
    enabled: !!activeLocId,
    queryFn: async () =>
      (
        await api.get(`/parking/locations/${activeLocId}/availability`, {
          params: { start_time: startIso, end_time: endIso, slot_type: slotType || undefined },
        })
      ).data,
  });

  const holdMutation = useMutation({
    mutationFn: async (slotId: string) =>
      (
        await api.post("/reservations/hold", {
          location_id: activeLocId,
          slot_id: slotId,
          start_time: startIso,
          end_time: endIso,
        })
      ).data,
    onSuccess: (res: Reservation) => {
      setError(null);
      setHeldReservation(res);
      qc.invalidateQueries({ queryKey: ["availability"] });
    },
    onError: (err: any) => setError(err.response?.data?.detail?.message || "Failed to hold slot"),
  });

  const initiatePayMutation = useMutation({
    mutationFn: async () => {
      const idemKey = `ui-${heldReservation!.id}-${Date.now()}`;
      return (
        await api.post("/payments/initiate", {
          reservation_id: heldReservation!.id,
          idempotency_key: idemKey,
          gateway: "SSLCOMMERZ",
        })
      ).data;
    },
    onSuccess: (data) => {
      setError(null);
      setPaymentData(data);
    },
    onError: (err: any) => setError(err.response?.data?.detail?.message || "Payment initiation failed"),
  });

  const verifySandboxMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post("/payments/sslcommerz/verify", {
          transaction_id: paymentData.transaction_id,
          val_id: `SANDBOX-VAL-${Date.now()}`,
        })
      ).data,
    onSuccess: (data) => {
      setConfirmedQr(data.qr_payload);
      qc.invalidateQueries({ queryKey: ["reservations"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Book Parking & QR Checkout</h1>
        <p className="text-sm text-slate-500">
          Search real-time slot availability, place a temporary hold, and pay via SSLCommerz
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {confirmedQr ? (
        <Card className="mx-auto max-w-md p-8 text-center">
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
          <h2 className="mt-3 text-lg font-bold text-slate-900">Booking Confirmed!</h2>
          <p className="mt-1 text-xs text-slate-500">
            Reference: <span className="font-mono font-semibold">{heldReservation?.booking_reference}</span>
          </p>
          <div className="my-6 flex justify-center rounded-xl border border-slate-200 bg-white p-4">
            <QRCodeSVG value={confirmedQr} size={180} />
          </div>
          <p className="break-all rounded-lg bg-slate-100 p-2 font-mono text-[11px] text-slate-700">
            {confirmedQr}
          </p>
          <Button
            className="mt-5 w-full"
            onClick={() => {
              setConfirmedQr(null);
              setHeldReservation(null);
              setPaymentData(null);
            }}
          >
            Book Another Slot
          </Button>
        </Card>
      ) : heldReservation ? (
        <Card className="mx-auto max-w-lg p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Complete Checkout</h2>
            <StatusBadge status={heldReservation.status} />
          </div>
          <div className="rounded-lg bg-slate-50 p-4 text-sm space-y-1">
            <div className="flex justify-between">
              <span className="text-slate-500">Booking Reference</span>
              <span className="font-mono font-semibold">{heldReservation.booking_reference}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Total Amount</span>
              <span className="font-bold text-slate-900">
                {heldReservation.currency} {heldReservation.estimated_amount}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-amber-700 pt-2">
              <Clock className="h-3.5 w-3.5" />
              Hold expires at {heldReservation.hold_expires_at ? new Date(heldReservation.hold_expires_at).toLocaleTimeString() : "soon"}
            </div>
          </div>

          {!paymentData ? (
            <Button className="w-full" onClick={() => initiatePayMutation.mutate()} disabled={initiatePayMutation.isPending}>
              <CreditCard className="h-4 w-4" />
              {initiatePayMutation.isPending ? "Initiating SSLCommerz..." : "Proceed to SSLCommerz Payment"}
            </Button>
          ) : (
            <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50/50 p-4">
              <div className="text-xs font-semibold text-blue-900">
                SSLCommerz Gateway Session Ready ({paymentData.transaction_id})
              </div>
              <p className="text-xs text-blue-700">
                {paymentData.is_mock_mode
                  ? "Running in local SSLCommerz Sandbox Mock Mode. Click below to simulate server-side IPN verification."
                  : "Complete payment on SSLCommerz."}
              </p>
              <Button className="w-full" onClick={() => verifySandboxMutation.mutate()} disabled={verifySandboxMutation.isPending}>
                {verifySandboxMutation.isPending ? "Verifying with Gateway..." : "Confirm & Verify Payment (Server-Side)"}
              </Button>
            </div>
          )}
        </Card>
      ) : (
        <>
          <Card className="p-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Location</label>
                <Select value={activeLocId} onChange={(e) => setLocationId(e.target.value)}>
                  {locations.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name} ({l.code})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Slot Category</label>
                <Select value={slotType} onChange={(e) => setSlotType(e.target.value)}>
                  <option value="">All Categories</option>
                  <option value="STANDARD">Standard</option>
                  <option value="COMPACT">Compact</option>
                  <option value="EV_CHARGING">EV Charging</option>
                  <option value="LARGE_VEHICLE">Large Vehicle</option>
                  <option value="MOTORCYCLE">Motorcycle</option>
                  <option value="ACCESSIBLE">Accessible</option>
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Duration (Hours)</label>
                <Input type="number" min={1} max={24} value={hours} onChange={(e) => setHours(Number(e.target.value) || 1)} />
              </div>
            </div>
          </Card>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {isFetching ? (
              <div className="text-sm text-slate-500">Checking real-time availability...</div>
            ) : (
              availableSlots.map((slot) => (
                <Card key={slot.id} className="p-4 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-base font-bold text-slate-900">{slot.slot_number}</span>
                      <StatusBadge status="AVAILABLE" />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">{slot.slot_type.replace(/_/g, " ")}</p>
                    <p className="mt-3 text-sm font-semibold text-slate-900">
                      BDT {slot.base_hourly_rate} / hr
                    </p>
                  </div>
                  <Button
                    className="mt-4 w-full"
                    size="sm"
                    onClick={() => holdMutation.mutate(slot.id)}
                    disabled={holdMutation.isPending}
                  >
                    Hold & Book
                  </Button>
                </Card>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
