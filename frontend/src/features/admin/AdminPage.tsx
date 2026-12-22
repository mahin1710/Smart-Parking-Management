import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useToast } from "@/components/Toast";
import { Button, Card, Input, Select, Skeleton, StatusBadge } from "@/components/ui";

export function AdminPage() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [form, setForm] = useState({ email: "", password: "", full_name: "", role: "GATE_OPERATOR" });

  const { data: org, isLoading: orgLoading } = useQuery<any>({
    queryKey: ["current-org"],
    queryFn: async () => (await api.get("/organizations/current")).data,
  });

  const { data: users = [] } = useQuery<any[]>({
    queryKey: ["org-users"],
    queryFn: async () => (await api.get("/organizations/users")).data,
  });

  const addUserMut = useMutation({
    mutationFn: async () => api.post("/organizations/users", form),
    onSuccess: () => {
      setForm({ email: "", password: "", full_name: "", role: "GATE_OPERATOR" });
      qc.invalidateQueries({ queryKey: ["org-users"] });
      toast({ type: "success", title: "Staff member invited" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Invite failed", description: err.response?.data?.detail?.message || "Check fields" });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">Organization & RBAC</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">Manage tenant settings, staff roles, and operational policies</p>
      </div>

      {orgLoading ? (
        <Card className="p-5"><Skeleton className="h-12 w-full" /></Card>
      ) : org && (
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Organization Profile</h2>
          <div className="grid gap-4 sm:grid-cols-4 text-xs">
            <div><span className="text-slate-500">Name:</span> <span className="font-semibold">{org.name}</span></div>
            <div><span className="text-slate-500">Slug:</span> <span className="font-mono">{org.slug}</span></div>
            <div><span className="text-slate-500">Hold TTL:</span> <span className="font-semibold">{org.hold_ttl_minutes} min</span></div>
            <div><span className="text-slate-500">Grace Period:</span> <span className="font-semibold">{org.grace_period_minutes} min</span></div>
          </div>
        </Card>
      )}

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">Invite Staff Member</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <Input placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <Input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <Input placeholder="Password (min 8 chars)" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="ORGANIZATION_ADMIN">Organization Admin</option>
            <option value="LOCATION_MANAGER">Location Manager</option>
            <option value="FINANCE_MANAGER">Finance Manager</option>
            <option value="GATE_OPERATOR">Gate Operator</option>
            <option value="SECURITY_STAFF">Security Staff</option>
            <option value="CUSTOMER">Customer</option>
          </Select>
        </div>
        <Button onClick={() => addUserMut.mutate()} disabled={addUserMut.isPending}>Add Member</Button>
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Organization Members</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{u.full_name}</td>
                  <td className="px-4 py-3 text-slate-600">{u.email}</td>
                  <td className="px-4 py-3 font-mono">{u.role}</td>
                  <td className="px-4 py-3"><StatusBadge status={u.is_active ? "ONLINE" : "OFFLINE"} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
