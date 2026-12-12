import React, { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Car, CheckCircle2, CreditCard, DoorOpen, QrCode, ShieldAlert, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, Input, Select, StatusBadge } from "@/components/ui";
import type { GateAccessLog, ParkingLocation, ParkingSlot } from "@/types/api";

interface GateSessionSummary {
  reservation_id: string;
  booking_reference: string;
  slot_id: string;
  slot_number: string | null;
  status: string;
  start_time: string;
  end_time: string;
  actual_entry_at: string | null;
}

interface GateDashboardData {
  recent_entries: GateAccessLog[];
  recent_exits: GateAccessLog[];
  invalid_scans: GateAccessLog[];
  currently_parked: GateSessionSummary[];
  active_reservations: GateSessionSummary[];
}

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
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraStatus, setCameraStatus] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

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

  const { data: dashboard } = useQuery<GateDashboardData>({
    queryKey: ["gate-dashboard", activeLocId],
    enabled: !!activeLocId,
    queryFn: async () => (await api.get("/reservations/gate/dashboard", { params: { location_id: activeLocId } })).data,
  });

  const invalidateGate = () => {
    qc.invalidateQueries({ queryKey: ["gate-logs"] });
    qc.invalidateQueries({ queryKey: ["gate-dashboard"] });
    qc.invalidateQueries({ queryKey: ["slots"] });
  };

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
      invalidateGate();
    },
  });

  const verifyExit = useMutation({
    mutationFn: async (confirmOverstayPayment: boolean = false) =>
      (
        await api.post("/reservations/gate/verify-exit", {
          location_id: activeLocId,
          qr_payload: qrPayload,
          license_plate: plate || undefined,
          confirm_overstay_payment: confirmOverstayPayment,
          overstay_payment_method: "CASH",
          confirm_slot_clear: true,
        })
      ).data,
    onSuccess: (data) => {
      setScanResult(data);
      invalidateGate();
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
        booking_reference: data.reservation.booking_reference,
        message: `Walk-in issued (${data.reservation.booking_reference}). QR: ${data.qr_payload}`,
      });
      setWalkInPlate("");
      invalidateGate();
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
    onSuccess: (log) => {
      setOverrideReason("");
      setScanResult({
        granted: true,
        action: log.action,
        message: `Manual override logged by operator (${log.reason}).`,
      });
      invalidateGate();
    },
  });

  const startCameraScan = async () => {
    if (cameraActive) {
      const stream = videoRef.current?.srcObject as MediaStream | null;
      stream?.getTracks().forEach((t) => t.stop());
      setCameraActive(false);
      setCameraStatus(null);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      setCameraActive(true);
      if (videoRef.current) videoRef.current.srcObject = stream;
      if ("BarcodeDetector" in window) {
        setCameraStatus("Camera active — point QR ticket at camera.");
        const detector = new (window as any).BarcodeDetector({ formats: ["qr_code"] });
        const tick = async () => {
          if (!videoRef.current || !videoRef.current.srcObject) return;
          try {
            const codes = await detector.detect(videoRef.current);
            if (codes.length > 0 && codes[0].rawValue) {
              setQrPayload(codes[0].rawValue);
              setCameraStatus(`Scanned QR: ${codes[0].rawValue.slice(0, 20)}...`);
            }
          } catch {
            // ignore frame detection error
          }
          requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
      } else {
        setCameraStatus("Camera stream active. Browser BarcodeDetector unavailable — paste QR token or use USB scanner.");
      }
    } catch {
      setCameraStatus("Camera permission denied or unavailable. Use USB scanner or paste QR token.");
    }
  };

  const vacantSlots = slots.filter((s) => s.occupancy_status === "VACANT" && s.is_active);
  const recentEntries = dashboard?.recent_entries || [];
  const recentExits = dashboard?.recent_exits || [];
  const invalidScans = dashboard?.invalid_scans || [];
  const currentlyParked = dashboard?.currently_parked || [];
  const activeReservations = dashboard?.active_reservations || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Gate Operator Console</h1>
          <p className="text-sm text-slate-500">
            Software access-control & scanner simulation — QR entry/exit verification, overstay settlement, and audited overrides
          </p>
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

      {/* KPI Summary Strip */}
      <div className="grid gap-3 grid-cols-2 md:grid-cols-5">
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">Recent Entries</div>
          <div className="mt-1 text-xl font-bold text-emerald-700">{recentEntries.length}</div>
        </Card>
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">Recent Exits</div>
          <div className="mt-1 text-xl font-bold text-blue-700">{recentExits.length}</div>
        </Card>
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">Invalid Scans</div>
          <div className="mt-1 text-xl font-bold text-rose-700">{invalidScans.length}</div>
        </Card>
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">Currently Parked</div>
          <div className="mt-1 text-xl font-bold text-slate-900">{currentlyParked.length}</div>
        </Card>
        <Card className="p-3.5">
          <div className="text-xs text-slate-500">Active Reservations</div>
          <div className="mt-1 text-xl font-bold text-amber-700">{activeReservations.length}</div>
        </Card>
      </div>

      {scanResult && (
        <Card
          className={`p-4 border-l-4 ${
            scanResult.granted
              ? "border-l-emerald-500 bg-emerald-50/40"
              : scanResult.payment_required
                ? "border-l-amber-500 bg-amber-50/50"
                : "border-l-rose-500 bg-rose-50/40"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-sm font-bold text-slate-900">{scanResult.action}</div>
              <div className="mt-0.5 break-all text-xs text-slate-700">{scanResult.message}</div>
              {(scanResult.booking_reference || scanResult.slot_number || scanResult.vehicle_plate) && (
                <div className="mt-1.5 flex flex-wrap gap-3 text-xs text-slate-600">
                  {scanResult.booking_reference && (
                    <span>Ref: <strong className="font-mono">{scanResult.booking_reference}</strong></span>
                  )}
                  {scanResult.slot_number && (
                    <span>Slot: <strong className="font-mono">{scanResult.slot_number}</strong></span>
                  )}
                  {scanResult.vehicle_plate && (
                    <span>Plate: <strong className="font-mono">{scanResult.vehicle_plate}</strong></span>
                  )}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              {scanResult.payment_required && (
                <Button size="sm" onClick={() => verifyExit.mutate(true)} disabled={verifyExit.isPending}>
                  <CreditCard className="h-3.5 w-3.5" />
                  Confirm Overstay Payment & Exit
                </Button>
              )}
              <StatusBadge status={scanResult.granted ? "ENTRY_GRANTED" : scanResult.payment_required ? "PAYMENT_PENDING" : "ENTRY_DENIED"} />
            </div>
          </div>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <QrCode className="h-4 w-4 text-blue-600" />
              QR Ticket Scanner
            </div>
            <Button size="sm" variant="outline" onClick={startCameraScan}>
              <Camera className="h-3.5 w-3.5" />
              {cameraActive ? "Stop Camera" : "Camera"}
            </Button>
          </div>
          {cameraActive && (
            <div className="overflow-hidden rounded-lg border border-slate-200 bg-black">
              <video ref={videoRef} autoPlay playsInline muted className="h-36 w-full object-cover" />
            </div>
          )}
          {cameraStatus && <p className="text-[11px] text-slate-600">{cameraStatus}</p>}
          <Input
            placeholder="Scan or paste PFQR... token"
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
            <Button variant="secondary" onClick={() => verifyExit.mutate(false)} disabled={!qrPayload || verifyExit.isPending}>
              Verify Exit
            </Button>
          </div>
          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span>Scanner Simulator:</span>
            <button
              type="button"
              onClick={() => setQrPayload("PFQR.INVALID_SIM_TOKEN.0000000000000000")}
              className="text-blue-600 hover:underline"
            >
              Test Invalid Scan
            </button>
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
            Manual Exception Override (Audited)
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
          <p className="text-[11px] text-slate-500">
            All overrides record operator ID, timestamp, and reason in immutable gate & audit logs.
          </p>
        </Card>
      </div>

      {/* Currently Parked & Active Reservations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3">
            <Car className="h-4 w-4 text-rose-600" />
            <h2 className="text-sm font-semibold text-slate-900">Currently Parked Vehicles ({currentlyParked.length})</h2>
          </div>
          <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
            {currentlyParked.length === 0 ? (
              <div className="p-4 text-xs text-slate-500">No vehicles currently inside.</div>
            ) : (
              currentlyParked.map((s) => (
                <div key={s.reservation_id} className="flex items-center justify-between px-4 py-2.5 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-slate-900">{s.booking_reference}</span>
                    <span className="ml-2 text-slate-500">Slot {s.slot_number || "—"}</span>
                  </div>
                  <span className="text-slate-500">
                    Entered {s.actual_entry_at ? new Date(s.actual_entry_at).toLocaleTimeString() : "—"}
                  </span>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card className="overflow-hidden">
          <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3">
            <CheckCircle2 className="h-4 w-4 text-amber-600" />
            <h2 className="text-sm font-semibold text-slate-900">Active Reservations Awaiting Entry ({activeReservations.length})</h2>
          </div>
          <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
            {activeReservations.length === 0 ? (
              <div className="p-4 text-xs text-slate-500">No upcoming active reservations.</div>
            ) : (
              activeReservations.map((s) => (
                <div key={s.reservation_id} className="flex items-center justify-between px-4 py-2.5 text-xs">
                  <div>
                    <span className="font-mono font-semibold text-slate-900">{s.booking_reference}</span>
                    <span className="ml-2 text-slate-500">Slot {s.slot_number || "—"}</span>
                  </div>
                  <span className="text-slate-500">
                    {new Date(s.start_time).toLocaleTimeString()} – {new Date(s.end_time).toLocaleTimeString()}
                  </span>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Recent Entries, Exits, and Invalid Scans */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="overflow-hidden">
          <div className="border-b border-slate-200 px-5 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Recent Entries & Exits</h2>
          </div>
          <div className="overflow-x-auto max-h-64 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-2">Time</th>
                  <th className="px-4 py-2">Action</th>
                  <th className="px-4 py-2">Plate</th>
                  <th className="px-4 py-2">Note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[...recentEntries, ...recentExits]
                  .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
                  .slice(0, 15)
                  .map((log) => (
                    <tr key={log.id}>
                      <td className="px-4 py-2 text-slate-500">{new Date(log.created_at).toLocaleTimeString()}</td>
                      <td className="px-4 py-2"><StatusBadge status={log.action} /></td>
                      <td className="px-4 py-2 font-mono">{log.license_plate || "—"}</td>
                      <td className="px-4 py-2 text-slate-700">{log.reason || "—"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="overflow-hidden">
          <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3">
            <XCircle className="h-4 w-4 text-rose-600" />
            <h2 className="text-sm font-semibold text-slate-900">Invalid & Denied Scans ({invalidScans.length})</h2>
          </div>
          <div className="overflow-x-auto max-h-64 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-4 py-2">Time</th>
                  <th className="px-4 py-2">Action</th>
                  <th className="px-4 py-2">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invalidScans.map((log) => (
                  <tr key={log.id}>
                    <td className="px-4 py-2 text-slate-500">{new Date(log.created_at).toLocaleTimeString()}</td>
                    <td className="px-4 py-2"><StatusBadge status={log.action} /></td>
                    <td className="px-4 py-2 text-rose-700">{log.reason || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </div>
  );
}
