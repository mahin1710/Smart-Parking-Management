import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Cpu, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, Input, Select, StatusBadge } from "@/components/ui";
import type { HardwareDevice, ParkingLocation } from "@/types/api";

export function HardwarePage() {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ location_id: "", name: "", device_code: "", device_type: "QR_SCANNER" });
  const [issuedSecret, setIssuedSecret] = useState<string | null>(null);

  const { data: devices = [] } = useQuery<HardwareDevice[]>({
    queryKey: ["hardware-devices"],
    queryFn: async () => (await api.get("/hardware/devices")).data,
  });

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const registerMut = useMutation({
    mutationFn: async () =>
      (
        await api.post("/hardware/devices", {
          ...form,
          location_id: form.location_id || locations[0]?.id,
        })
      ).data,
    onSuccess: (data) => {
      setIssuedSecret(data.device_secret);
      setShowAdd(false);
      qc.invalidateQueries({ queryKey: ["hardware-devices"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Hardware & IoT Registry</h1>
          <p className="text-sm text-slate-500">QR scanners, barrier gates, ultrasonic sensors, and MQTT bridges</p>
        </div>
        <Button onClick={() => setShowAdd(!showAdd)}>
          <Plus className="h-4 w-4" />
          Register Device
        </Button>
      </div>

      {issuedSecret && (
        <Card className="border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="font-bold">Device Secret Issued (copy now — shown once):</div>
          <code className="mt-1 block font-mono">{issuedSecret}</code>
        </Card>
      )}

      {showAdd && (
        <Card className="p-5 space-y-3">
          <div className="grid gap-3 sm:grid-cols-4">
            <Select value={form.location_id || locations[0]?.id || ""} onChange={(e) => setForm({ ...form, location_id: e.target.value })}>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>{l.name}</option>
              ))}
            </Select>
            <Input placeholder="Device Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <Input placeholder="Code (e.g. DEV-GUL-02)" value={form.device_code} onChange={(e) => setForm({ ...form, device_code: e.target.value })} />
            <Select value={form.device_type} onChange={(e) => setForm({ ...form, device_type: e.target.value })}>
              <option value="QR_SCANNER">QR Scanner</option>
              <option value="BARRIER_GATE">Barrier Gate</option>
              <option value="PARKING_SENSOR">Parking Sensor</option>
              <option value="IOT_GATEWAY">IoT Gateway</option>
              <option value="MQTT_BRIDGE">MQTT Bridge</option>
            </Select>
          </div>
          <Button onClick={() => registerMut.mutate()}>Save Device</Button>
        </Card>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {devices.map((dev) => (
          <Card key={dev.id} className="p-5">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2.5">
                <div className="rounded-lg bg-slate-100 p-2 text-slate-700">
                  <Cpu className="h-4 w-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">{dev.name}</h3>
                  <p className="font-mono text-xs text-slate-500">{dev.device_code}</p>
                </div>
              </div>
              <StatusBadge status={dev.status} />
            </div>
            <div className="mt-4 flex justify-between text-xs text-slate-500">
              <span>Type: {dev.device_type.replace(/_/g, " ")}</span>
              <span>FW: {dev.firmware_version || "N/A"}</span>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
