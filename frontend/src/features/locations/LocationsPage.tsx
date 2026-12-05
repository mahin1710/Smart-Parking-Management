import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import L from "leaflet";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, EmptyState, Input, Select, StatusBadge } from "@/components/ui";
import type { ParkingFloor, ParkingLocation, ParkingSlot, ParkingZone } from "@/types/api";

// Fix Leaflet default marker icons in Vite
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
});

export function LocationsPage() {
  const qc = useQueryClient();
  const [selectedLocId, setSelectedLocId] = useState<string>("");
  const [showAddLoc, setShowAddLoc] = useState(false);
  const [locForm, setLocForm] = useState({ name: "", code: "", address: "", city: "Dhaka", latitude: "23.8103", longitude: "90.4125", total_capacity: "50" });

  const { data: locations = [], isLoading } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const activeLoc = locations.find((l) => l.id === selectedLocId) || locations[0];

  const { data: floors = [] } = useQuery<ParkingFloor[]>({
    queryKey: ["floors", activeLoc?.id],
    enabled: !!activeLoc?.id,
    queryFn: async () => (await api.get(`/parking/locations/${activeLoc!.id}/floors`)).data,
  });

  const { data: zones = [] } = useQuery<ParkingZone[]>({
    queryKey: ["zones", activeLoc?.id],
    enabled: !!activeLoc?.id,
    queryFn: async () => (await api.get(`/parking/locations/${activeLoc!.id}/zones`)).data,
  });

  const { data: slots = [] } = useQuery<ParkingSlot[]>({
    queryKey: ["slots", activeLoc?.id],
    enabled: !!activeLoc?.id,
    queryFn: async () => (await api.get(`/parking/locations/${activeLoc!.id}/slots`)).data,
  });

  const createLocMut = useMutation({
    mutationFn: async () =>
      api.post("/parking/locations", {
        ...locForm,
        latitude: Number(locForm.latitude),
        longitude: Number(locForm.longitude),
        total_capacity: Number(locForm.total_capacity),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["locations"] });
      setShowAddLoc(false);
    },
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading parking facilities...</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Locations & Slot Grid</h1>
          <p className="text-sm text-slate-500">Geo-located parking facilities, floors, zones, and live slot status</p>
        </div>
        <Button onClick={() => setShowAddLoc(!showAddLoc)}>
          <Plus className="h-4 w-4" />
          Add Location
        </Button>
      </div>

      {showAddLoc && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">New Parking Location</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input placeholder="Location Name" value={locForm.name} onChange={(e) => setLocForm({ ...locForm, name: e.target.value })} />
            <Input placeholder="Code (e.g. DHK-UTT-03)" value={locForm.code} onChange={(e) => setLocForm({ ...locForm, code: e.target.value })} />
            <Input placeholder="Address" value={locForm.address} onChange={(e) => setLocForm({ ...locForm, address: e.target.value })} />
            <Input placeholder="Latitude" value={locForm.latitude} onChange={(e) => setLocForm({ ...locForm, latitude: e.target.value })} />
            <Input placeholder="Longitude" value={locForm.longitude} onChange={(e) => setLocForm({ ...locForm, longitude: e.target.value })} />
            <Input placeholder="Capacity" type="number" value={locForm.total_capacity} onChange={(e) => setLocForm({ ...locForm, total_capacity: e.target.value })} />
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setShowAddLoc(false)}>Cancel</Button>
            <Button onClick={() => createLocMut.mutate()} disabled={createLocMut.isPending}>Save Location</Button>
          </div>
        </Card>
      )}

      {locations.length === 0 ? (
        <EmptyState title="No parking locations" description="Create your first parking location to configure floors, zones, and slots." />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2 overflow-hidden">
              <div className="h-72 w-full">
                <MapContainer
                  center={[activeLoc.latitude, activeLoc.longitude]}
                  zoom={13}
                  style={{ height: "100%", width: "100%" }}
                >
                  <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />
                  {locations.map((loc) => (
                    <Marker key={loc.id} position={[loc.latitude, loc.longitude]}>
                      <Popup>
                        <div className="text-xs">
                          <div className="font-bold">{loc.name}</div>
                          <div>{loc.address}</div>
                          <div className="mt-1 text-blue-600 font-medium">Capacity: {loc.total_capacity}</div>
                        </div>
                      </Popup>
                    </Marker>
                  ))}
                </MapContainer>
              </div>
            </Card>

            <Card className="p-4 space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">Facilities ({locations.length})</h3>
              <div className="space-y-2">
                {locations.map((loc) => (
                  <button
                    key={loc.id}
                    onClick={() => setSelectedLocId(loc.id)}
                    className={`w-full rounded-lg border p-3 text-left transition ${
                      activeLoc?.id === loc.id
                        ? "border-blue-500 bg-blue-50/50"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-slate-900">{loc.name}</span>
                      <span className="font-mono text-[11px] text-slate-500">{loc.code}</span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">{loc.address}</p>
                    <div className="mt-2 flex gap-3 text-[11px] text-slate-600">
                      <span>{floors.length} Floors</span>
                      <span>•</span>
                      <span>{zones.length} Zones</span>
                    </div>
                  </button>
                ))}
              </div>
            </Card>
          </div>

          <Card className="p-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Live Slot Grid — {activeLoc?.name}
                </h2>
                <p className="text-xs text-slate-500">
                  {slots.filter((s) => s.occupancy_status === "VACANT").length} Vacant •{" "}
                  {slots.filter((s) => s.occupancy_status === "OCCUPIED").length} Occupied
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-6 xl:grid-cols-8">
              {slots.map((slot) => (
                <div
                  key={slot.id}
                  className={`rounded-lg border p-3 text-center ${
                    slot.occupancy_status === "VACANT"
                      ? "border-emerald-200 bg-emerald-50/40"
                      : slot.occupancy_status === "OCCUPIED"
                      ? "border-amber-200 bg-amber-50/50"
                      : "border-rose-200 bg-rose-50/50"
                  }`}
                >
                  <div className="font-mono text-sm font-bold text-slate-900">{slot.slot_number}</div>
                  <div className="mt-0.5 text-[10px] font-medium text-slate-500">
                    {slot.slot_type.replace(/_/g, " ")}
                  </div>
                  <div className="mt-1 text-xs font-semibold text-slate-700">
                    BDT {slot.base_hourly_rate}/hr
                  </div>
                  <div className="mt-2">
                    <StatusBadge status={slot.occupancy_status} />
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
