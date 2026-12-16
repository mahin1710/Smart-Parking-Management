import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Clock, Cpu, History, Plus, Settings2, Terminal, X } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Button, Card, Input, Select, StatusBadge } from "@/components/ui";
import type { HardwareDevice, ParkingLocation } from "@/types/api";

interface HardwareCommand {
  id: string;
  device_id: string;
  command_type: string;
  status: string;
  error_message: string | null;
  created_at: string;
  acknowledged_at: string | null;
}

interface HardwareEvent {
  id: string;
  event_type: string;
  reconciled_status: string | null;
  payload_json: Record<string, any>;
  created_at: string;
}

export function HardwarePage() {
  const qc = useQueryClient();
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ location_id: "", name: "", device_code: "", device_type: "QR_SCANNER" });
  const [issuedSecret, setIssuedSecret] = useState<string | null>(null);
  const [eventsDevice, setEventsDevice] = useState<HardwareDevice | null>(null);
  const [configDevice, setConfigDevice] = useState<HardwareDevice | null>(null);
  const [configText, setConfigText] = useState("{}");

  const { data: devices = [] } = useQuery<HardwareDevice[]>({
    queryKey: ["hardware-devices"],
    queryFn: async () => (await api.get("/hardware/devices")).data,
  });

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const { data: commands = [] } = useQuery<HardwareCommand[]>({
    queryKey: ["hardware-commands"],
    queryFn: async () => (await api.get("/hardware/commands")).data,
  });

  const { data: deviceEvents = [] } = useQuery<HardwareEvent[]>({
    queryKey: ["hardware-events", eventsDevice?.id],
    enabled: !!eventsDevice?.id,
    queryFn: async () => (await api.get(`/hardware/devices/${eventsDevice!.id}/events`)).data,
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

  const updateDeviceMut = useMutation({
    mutationFn: async ({ id, data }: { id: string; data: Record<string, any> }) =>
      api.patch(`/hardware/devices/${id}`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["hardware-devices"] });
      setConfigDevice(null);
    },
  });

  const expireTimeoutsMut = useMutation({
    mutationFn: async () => api.post("/hardware/commands/expire-timeouts"),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["hardware-commands"] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Hardware & IoT Integration</h1>
          <p className="text-sm text-slate-500">
            QR scanners, barrier gates, ultrasonic & magnetic sensors, MQTT bridges, and command queue
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => expireTimeoutsMut.mutate()}>
            <Clock className="h-4 w-4" />
            Check Timeouts
          </Button>
          <Button onClick={() => setShowAdd(!showAdd)}>
            <Plus className="h-4 w-4" />
            Register Device
          </Button>
        </div>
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
              <option value="ULTRASONIC_SENSOR">Ultrasonic Sensor</option>
              <option value="MAGNETIC_SENSOR">Magnetic Sensor</option>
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
          <Card key={dev.id} className="p-5 space-y-3">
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
            <div className="flex justify-between text-xs text-slate-500">
              <span>Type: {dev.device_type.replace(/_/g, " ")}</span>
              <span>FW: {dev.firmware_version || "N/A"}</span>
            </div>
            <div className="text-[11px] text-slate-500">
              Last Seen: {dev.last_seen_at ? new Date(dev.last_seen_at).toLocaleString() : "Never"}
            </div>
            <div className="flex gap-2 pt-1">
              <Button size="sm" variant="outline" onClick={() => setEventsDevice(dev)}>
                <History className="h-3.5 w-3.5" />
                Events
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setConfigDevice(dev);
                  setConfigText(JSON.stringify((dev as any).metadata_json?.config || {}, null, 2));
                }}
              >
                <Settings2 className="h-3.5 w-3.5" />
                Config
              </Button>
            </div>
          </Card>
        ))}
      </div>

      {/* Hardware Command Queue & Manual Fallback */}
      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
          <div className="flex items-center gap-2">
            <Terminal className="h-4 w-4 text-blue-600" />
            <h2 className="text-sm font-semibold text-slate-900">Hardware Command Queue</h2>
          </div>
          <Link to="/gate" className="text-xs font-medium text-blue-600 hover:underline">
            Hardware unavailable? Open Gate Manual Fallback →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-2.5">Command</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Created</th>
                <th className="px-4 py-2.5">Note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {commands.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-4 text-slate-500">
                    No hardware commands dispatched yet.
                  </td>
                </tr>
              ) : (
                commands.slice(0, 15).map((cmd) => (
                  <tr key={cmd.id}>
                    <td className="px-4 py-2.5 font-mono font-semibold">{cmd.command_type}</td>
                    <td className="px-4 py-2.5"><StatusBadge status={cmd.status} /></td>
                    <td className="px-4 py-2.5 text-slate-500">{new Date(cmd.created_at).toLocaleString()}</td>
                    <td className="px-4 py-2.5 text-slate-600">{cmd.error_message || (cmd.acknowledged_at ? "Acked" : "Awaiting device")}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      {eventsDevice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-lg p-5 space-y-3 max-h-[80vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-blue-600" />
                <h3 className="text-sm font-semibold text-slate-900">Event History — {eventsDevice.device_code}</h3>
              </div>
              <button onClick={() => setEventsDevice(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="divide-y divide-slate-100">
              {deviceEvents.length === 0 ? (
                <p className="text-xs text-slate-500">No events recorded for this device.</p>
              ) : (
                deviceEvents.map((ev) => (
                  <div key={ev.id} className="py-2 text-xs">
                    <div className="flex justify-between font-medium">
                      <span>{ev.event_type}</span>
                      <span className="text-slate-400">{new Date(ev.created_at).toLocaleString()}</span>
                    </div>
                    {ev.reconciled_status && <div className="text-slate-600">Status: {ev.reconciled_status}</div>}
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      )}

      {configDevice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <Card className="w-full max-w-md p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Configure {configDevice.device_code}</h3>
              <button onClick={() => setConfigDevice(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>
            <textarea
              rows={6}
              value={configText}
              onChange={(e) => setConfigText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 p-2 font-mono text-xs"
            />
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setConfigDevice(null)}>Cancel</Button>
              <Button
                onClick={() => {
                  try {
                    const parsed = JSON.parse(configText);
                    updateDeviceMut.mutate({ id: configDevice.id, data: { config_json: parsed } });
                  } catch {
                    // invalid JSON ignored
                  }
                }}
              >
                Save Config
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
