import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DoorOpen, QrCode, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, Input, Select, StatusBadge } from "@/components/ui";
import type { GateAccessLog, ParkingLocation, ParkingSlot } from "@/types/api";

export function GateConsolePage() {
  const qc = useQueryClient();
  const [locationId, setLocationId] = useState("");
  const [qrPayload, setQrPayload] = useState("");
  const [plate, setPlate] = useState("");
  const [scanResult, setScanResult] = useState<any>(null);
  const [walkInSlotId, setWalkInSlotId] = useState("");
  const [walkInPlate, setWalkInPlate] = useState("");
  const [walkInHours, setWalkInHours] = useState(2);
  const [overrideReason, setOverrideReason] = useState("");

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const activeLocId = locationId || locations[0]?.id || "";

  const { data: slots = [] } = useQuery<ParkingSlot[]>({
    queryKey: ["slots", activeLocId],
    enabled: !!activeLocId,
    queryFn: async () => (await api.get(`/parking/locations/${activeLocId}/slots`)).data,
  });

  const { data: gateLogs = [] } = useQuery<GateAccessLog[]>({
    queryKey: ["gate-logs", activeLocId],
    enabled: !!activeLocId,
    queryFn: async () => (await api.get("/reservations/gate/logs", { params: { location_id: activeLocId } })).data,
  });

  const verifyEntry = useMutation({
    mutationFn: async () =>
      (
        await api.post("/reservations/gate/verify-entry", {
          location_id: activeLocId,
          qr_payload: qrPayload,
          license_plate: plate || undefined,
        })
      ).data,
    onSuccess: (data) => {
      setScanResult(data);
      qc.invalidateQueries({ queryKey: ["gate-logs"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
  });

  const verifyExit = useMutation({
    mutationFn: async () =>
      (
        await api.post("/reservations/gate/verify-exit", {
          location_id: activeLocId,
          qr_payload: qrPayload,
          license_plate: plate || undefined,
        })
      ).data,
    onSuccess: (data) => {
      setScanResult(data);
      qc.invalidateQueries({ queryKey: ["gate-logs"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
  });

  const walkInMut = useMutation({
    mutationFn: async () =>
      (
        await api.post("/reservations/walk-in", {
          location_id: activeLocId,
          slot_id: walkInSlotId || vacantSlots[0]?.id,
          license_plate: walkInPlate,
          estimated_hours: walkInHours,
        })
      ).data,
    onSuccess: (data) => {
      setScanResult({
        granted: true,
        action: "WALK_IN_ISSUED",
        message: `Walk-in issued (${data.reservation.booking_reference}). QR: ${data.qr_payload}`,
      });
      setWalkInPlate("");
      qc.invalidateQueries({ queryKey: ["gate-logs"] });
      qc.invalidateQueries({ queryKey: ["slots"] });
    },
  });

  const manualOpenMut = useMutation({
    mutationFn: async () =>
      (
        await api.post("/reservations/gate/manual-open", {
          location_id: activeLocId,
          reason: overrideReason,
          license_plate: plate || undefined,
        })
      ).data,
    onSuccess: () => {
      setOverrideReason("");
      qc.invalidateQueries({ queryKey: ["gate-logs"] });
    },
  });

  const vacantSlots = slots.filter((s) => s.occupancy_status === "VACANT");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Gate Operator Console</h1>
          <p className="text-sm text-slate-500">QR entry/exit verification, walk-in ticketing, and barrier control</p>
        </div>
        <div className="w-64">
          <Select value={activeLocId} onChange={(e) => setLocationId(e.target.value)}>
            {locations.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {scanResult && (
        <Card
          className={`p-4 border-l-4 ${
            scanResult.granted ? "border-l-emerald-500 bg-emerald-50/40" : "border-l-rose-500 bg-rose-50/40"
          }`}
        >
          <div className="flex items-center justify-between">
            <div>
              <div className="text-sm font-bold text-slate-900">{scanResult.action}</div>
              <div className="mt-0.5 break-all text-xs text-slate-700">{scanResult.message}</div>
            </div>
            <StatusBadge status={scanResult.granted ? "ENTRY_GRANTED" : "ENTRY_DENIED"} />
          </div>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <QrCode className="h-4 w-4 text-blue-600" />
            QR Ticket Verification
          </div>
          <Input
            placeholder="Paste or scan PFQR... token"
            value={qrPayload}
            onChange={(e) => setQrPayload(e.target.value)}
          />
          <Input
            placeholder="License plate (optional)"
            value={plate}
            onChange={(e) => setPlate(e.target.value)}
          />
          <div className="grid grid-cols-2 gap-2">
            <Button onClick={() => verifyEntry.mutate()} disabled={!qrPayload || verifyEntry.isPending}>
              Verify Entry
            </Button>
            <Button variant="secondary" onClick={() => verifyExit.mutate()} disabled={!qrPayload || verifyExit.isPending}>
              Verify Exit
            </Button>
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <DoorOpen className="h-4 w-4 text-emerald-600" />
            Walk-in Vehicle Entry
          </div>
          <Select value={walkInSlotId || vacantSlots[0]?.id || ""} onChange={(e) => setWalkInSlotId(e.target.value)}>
            {vacantSlots.map((s) => (
              <option key={s.id} value={s.id}>
                {s.slot_number} ({s.slot_type})
              </option>
            ))}
          </Select>
          <Input
            placeholder="License Plate (e.g. DHK-GA-1122)"
            value={walkInPlate}
            onChange={(e) => setWalkInPlate(e.target.value)}
          />
          <Input
            type="number"
            min={1}
            max={72}
            value={walkInHours}
            onChange={(e) => setWalkInHours(Number(e.target.value) || 1)}
          />
          <Button
            className="w-full"
            onClick={() => walkInMut.mutate()}
            disabled={!walkInPlate || vacantSlots.length === 0 || walkInMut.isPending}
          >
            Issue Walk-in Ticket & Open Gate
          </Button>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ShieldAlert className="h-4 w-4 text-amber-600" />
            Manual Barrier Override (Audited)
          </div>
          <Input
            placeholder="Mandatory reason for manual override"
            value={overrideReason}
            onChange={(e) => setOverrideReason(e.target.value)}
          />
          <Button
            variant="danger"
            className="w-full"
            onClick={() => manualOpenMut.mutate()}
            disabled={overrideReason.length < 3 || manualOpenMut.isPending}
          >
            Trigger Manual Barrier Open
          </Button>
        </Card>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Gate Access Audit Stream</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Plate</th>
                <th className="px-4 py-2.5">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {gateLogs.map((log) => (
                <tr key={log.id}>
                  <td className="px-4 py-2.5 text-slate-500">{new Date(log.created_at).toLocaleString()}</td>
                  <td className="px-4 py-2.5"><StatusBadge status={log.action} /></td>
                  <td className="px-4 py-2.5 font-mono">{log.license_plate || "—"}</td>
                  <td className="px-4 py-2.5 text-slate-700">{log.reason || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
