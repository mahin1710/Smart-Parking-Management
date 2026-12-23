import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/app/AuthContext";
import { useToast } from "@/components/Toast";
import {
  Button,
  Card,
  EmptyState,
  Input,
  Select,
  Skeleton,
  StatusBadge,
} from "@/components/ui";

function QuotaBar({ label, used, limit }: { label: string; used: number; limit: number }) {
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
  const over = used >= limit;
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-slate-600 dark:text-slate-300">{label}</span>
        <span className={over ? "font-semibold text-rose-600 dark:text-rose-400" : "text-slate-700 dark:text-slate-200"}>
          {used} / {limit}
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div
          className={`h-full rounded-full transition-all ${over ? "bg-rose-500" : pct > 80 ? "bg-amber-500" : "bg-blue-600"}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function AdminPage() {
  const qc = useQueryClient();
  const { user } = useAuth();
  const { toast } = useToast();
  const [tab, setTab] = useState<"org" | "billing" | "platform">("org");
  const [form, setForm] = useState({ email: "", password: "", full_name: "", role: "GATE_OPERATOR" });
  const [profileForm, setProfileForm] = useState({
    name: "",
    legal_name: "",
    registration_number: "",
    tax_id: "",
    contact_email: "",
    contact_phone: "",
    address: "",
    city: "",
  });
  const [newPlan, setNewPlan] = useState({
    name: "",
    code: "",
    monthly_price: "9900",
    max_locations: "10",
    max_slots: "1000",
    max_staff: "30",
    max_devices: "50",
    trial_days: "14",
  });

  const { data: org, isLoading: orgLoading } = useQuery<any>({
    queryKey: ["current-org"],
    queryFn: async () => (await api.get("/organizations/current")).data,
  });

  useEffect(() => {
    if (org) {
      setProfileForm({
        name: org.name || "",
        legal_name: org.legal_name || "",
        registration_number: org.registration_number || "",
        tax_id: org.tax_id || "",
        contact_email: org.contact_email || "",
        contact_phone: org.contact_phone || "",
        address: org.address || "",
        city: org.city || "",
      });
    }
  }, [org]);

  const { data: users = [] } = useQuery<any[]>({
    queryKey: ["org-users"],
    queryFn: async () => (await api.get("/organizations/users")).data,
  });

  const { data: plans = [] } = useQuery<any[]>({
    queryKey: ["subscription-plans"],
    queryFn: async () => (await api.get("/organizations/plans?include_inactive=true")).data,
  });

  const { data: subSummary, isLoading: subLoading } = useQuery<any>({
    queryKey: ["current-subscription"],
    queryFn: async () => (await api.get("/organizations/current/subscription")).data,
    enabled: !!org?.id,
  });

  const { data: platformOverview, isLoading: platformLoading } = useQuery<any>({
    queryKey: ["platform-subscriptions"],
    queryFn: async () => (await api.get("/organizations/platform/subscriptions")).data,
    enabled: !!user?.is_super_admin && tab === "platform",
  });

  const addUserMut = useMutation({
    mutationFn: async () => api.post("/organizations/users", form),
    onSuccess: () => {
      setForm({ email: "", password: "", full_name: "", role: "GATE_OPERATOR" });
      qc.invalidateQueries({ queryKey: ["org-users"] });
      qc.invalidateQueries({ queryKey: ["current-subscription"] });
      toast({ type: "success", title: "Staff member invited" });
    },
    onError: (err: any) => {
      toast({
        type: "error",
        title: "Invite failed",
        description: err.response?.data?.detail?.message || "Check fields or plan quota",
      });
    },
  });

  const saveProfileMut = useMutation({
    mutationFn: async () => api.patch("/organizations/current", profileForm),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["current-org"] });
      qc.invalidateQueries({ queryKey: ["current-subscription"] });
      toast({ type: "success", title: "Business profile updated" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Update failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  const activateMut = useMutation({
    mutationFn: async (planId?: string) =>
      api.post("/organizations/current/subscription/activate", { plan_id: planId || null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["current-subscription"] });
      qc.invalidateQueries({ queryKey: ["current-org"] });
      toast({ type: "success", title: "Subscription activated" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Activation failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  const renewMut = useMutation({
    mutationFn: async () => api.post("/organizations/current/subscription/renew", { months: 1 }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["current-subscription"] });
      toast({ type: "success", title: "Subscription renewed for 1 month" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Renewal failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  const changePlanMut = useMutation({
    mutationFn: async (planId: string) =>
      api.post("/organizations/current/subscription/change-plan", { plan_id: planId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["current-subscription"] });
      qc.invalidateQueries({ queryKey: ["current-org"] });
      toast({ type: "success", title: "Plan updated (all existing business data preserved)" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Plan change failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  const verifyOrgMut = useMutation({
    mutationFn: async ({ orgId, status }: { orgId: string; status: string }) =>
      api.patch(`/organizations/${orgId}/verification`, { verification_status: status }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["platform-subscriptions"] });
      toast({ type: "success", title: "Business verification updated" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Verification failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  const expireOrgMut = useMutation({
    mutationFn: async (orgId: string) => api.post(`/organizations/${orgId}/subscription/expire`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["platform-subscriptions"] });
      toast({ type: "success", title: "Subscription marked expired (data preserved)" });
    },
  });

  const createPlanMut = useMutation({
    mutationFn: async () =>
      api.post("/organizations/plans", {
        name: newPlan.name,
        code: newPlan.code.toUpperCase(),
        monthly_price: Number(newPlan.monthly_price),
        max_locations: Number(newPlan.max_locations),
        max_slots: Number(newPlan.max_slots),
        max_staff: Number(newPlan.max_staff),
        max_devices: Number(newPlan.max_devices),
        trial_days: Number(newPlan.trial_days),
      }),
    onSuccess: () => {
      setNewPlan({
        name: "",
        code: "",
        monthly_price: "9900",
        max_locations: "10",
        max_slots: "1000",
        max_staff: "30",
        max_devices: "50",
        trial_days: "14",
      });
      qc.invalidateQueries({ queryKey: ["subscription-plans"] });
      toast({ type: "success", title: "Configurable plan created" });
    },
    onError: (err: any) => {
      toast({ type: "error", title: "Plan creation failed", description: err.response?.data?.detail?.message || "Error" });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">Organization & Subscription Admin</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Manage business profile, verification, staff RBAC, subscription plans, and billing history
          </p>
        </div>
        <div className="flex rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
          <button
            type="button"
            onClick={() => setTab("org")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === "org" ? "bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-white" : "text-slate-600 dark:text-slate-400"
            }`}
          >
            Business & Team
          </button>
          <button
            type="button"
            onClick={() => setTab("billing")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
              tab === "billing" ? "bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-white" : "text-slate-600 dark:text-slate-400"
            }`}
          >
            Subscription & Billing
          </button>
          {user?.is_super_admin && (
            <button
              type="button"
              onClick={() => setTab("platform")}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                tab === "platform" ? "bg-white text-slate-900 shadow-sm dark:bg-slate-800 dark:text-white" : "text-slate-600 dark:text-slate-400"
              }`}
            >
              Platform Subscriptions
            </button>
          )}
        </div>
      </div>

      {tab === "org" && (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Business Profile & Verification</h3>
                {org && <StatusBadge status={org.verification_status || "PENDING"} />}
              </div>
              {orgLoading ? (
                <div className="space-y-2.5">
                  <Skeleton className="h-4 w-48" />
                  <Skeleton className="h-4 w-36" />
                  <Skeleton className="h-4 w-40" />
                </div>
              ) : org ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      placeholder="Business Name"
                      value={profileForm.name}
                      onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })}
                    />
                    <Input
                      placeholder="Legal Name"
                      value={profileForm.legal_name}
                      onChange={(e) => setProfileForm({ ...profileForm, legal_name: e.target.value })}
                    />
                    <Input
                      placeholder="Registration Number"
                      value={profileForm.registration_number}
                      onChange={(e) => setProfileForm({ ...profileForm, registration_number: e.target.value })}
                    />
                    <Input
                      placeholder="Tax ID / TIN"
                      value={profileForm.tax_id}
                      onChange={(e) => setProfileForm({ ...profileForm, tax_id: e.target.value })}
                    />
                    <Input
                      placeholder="Contact Email"
                      value={profileForm.contact_email}
                      onChange={(e) => setProfileForm({ ...profileForm, contact_email: e.target.value })}
                    />
                    <Input
                      placeholder="Contact Phone"
                      value={profileForm.contact_phone}
                      onChange={(e) => setProfileForm({ ...profileForm, contact_phone: e.target.value })}
                    />
                    <Input
                      placeholder="City"
                      value={profileForm.city}
                      onChange={(e) => setProfileForm({ ...profileForm, city: e.target.value })}
                    />
                    <Input
                      placeholder="Address"
                      value={profileForm.address}
                      onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                    />
                  </div>
                  <div className="flex items-center justify-between pt-1 text-xs text-slate-500">
                    <span>Slug: <span className="font-mono">{org.slug}</span> • Currency: {org.currency}</span>
                    <Button onClick={() => saveProfileMut.mutate()} disabled={saveProfileMut.isPending}>
                      Save Profile
                    </Button>
                  </div>
                </div>
              ) : null}
            </Card>

            <Card className="p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">Invite Organization Staff</h3>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <Input placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
                <Input placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
                <Input type="password" placeholder="Initial Password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
                <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                  <option value="ORGANIZATION_ADMIN">Organization Admin</option>
                  <option value="LOCATION_MANAGER">Location Manager</option>
                  <option value="FINANCE_MANAGER">Finance Manager</option>
                  <option value="GATE_OPERATOR">Gate Operator</option>
                  <option value="SECURITY_STAFF">Security Staff</option>
                </Select>
              </div>
              <Button className="mt-3" onClick={() => addUserMut.mutate()} disabled={addUserMut.isPending}>
                Add Staff User
              </Button>
            </Card>
          </div>

          <Card className="overflow-hidden">
            <div className="border-b border-slate-200 px-5 py-3 dark:border-slate-800">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Organization Members</h3>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/50 dark:text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Email</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-3 font-medium text-slate-900 dark:text-slate-100">{u.full_name}</td>
                      <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{u.email}</td>
                      <td className="px-4 py-3"><StatusBadge status={u.role} /></td>
                      <td className="px-4 py-3"><StatusBadge status={u.is_active ? "ACTIVE" : "SUSPENDED"} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      {tab === "billing" && (
        <div className="space-y-6">
          {subLoading ? (
            <Card className="p-5"><Skeleton className="h-24 w-full" /></Card>
          ) : subSummary ? (
            <>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <Card className="p-5 lg:col-span-2">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                          {subSummary.plan?.name || "No Plan"} Plan
                        </h3>
                        {subSummary.subscription && <StatusBadge status={subSummary.subscription.status} />}
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        {subSummary.subscription
                          ? `Current cycle: ${new Date(subSummary.subscription.current_period_start).toLocaleDateString()} — ${new Date(subSummary.subscription.current_period_end).toLocaleDateString()}`
                          : "No active subscription record"}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {subSummary.subscription?.status !== "ACTIVE" && (
                        <Button onClick={() => activateMut.mutate(subSummary.plan?.id)} disabled={activateMut.isPending}>
                          Activate Subscription
                        </Button>
                      )}
                      <Button variant="secondary" onClick={() => renewMut.mutate()} disabled={renewMut.isPending}>
                        Renew +1 Month
                      </Button>
                    </div>
                  </div>

                  <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <QuotaBar label="Parking Locations" used={subSummary.usage.locations} limit={subSummary.limits.max_locations} />
                    <QuotaBar label="Parking Slots" used={subSummary.usage.slots} limit={subSummary.limits.max_slots} />
                    <QuotaBar label="Staff Accounts" used={subSummary.usage.staff} limit={subSummary.limits.max_staff} />
                    <QuotaBar label="Hardware Devices" used={subSummary.usage.devices} limit={subSummary.limits.max_devices} />
                  </div>
                </Card>

                <Card className="p-5">
                  <h3 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">Switch Plan (Upgrade / Downgrade)</h3>
                  <div className="space-y-2.5">
                    {plans.filter((p) => p.is_active).map((p) => {
                      const isCurrent = subSummary.plan?.id === p.id;
                      return (
                        <div key={p.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
                          <div>
                            <div className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                              {p.name} ({subSummary.organization.currency} {p.monthly_price}/mo)
                            </div>
                            <div className="text-[11px] text-slate-500">
                              {p.max_locations} loc • {p.max_slots} slots • {p.max_staff} staff
                            </div>
                          </div>
                          <Button
                            size="sm"
                            variant={isCurrent ? "secondary" : "primary"}
                            disabled={isCurrent || changePlanMut.isPending}
                            onClick={() => changePlanMut.mutate(p.id)}
                          >
                            {isCurrent ? "Current" : "Select"}
                          </Button>
                        </div>
                      );
                    })}
                  </div>
                </Card>
              </div>

              <Card className="overflow-hidden">
                <div className="border-b border-slate-200 px-5 py-3 dark:border-slate-800">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Subscription Invoices & Payment History</h3>
                </div>
                {subSummary.invoices.length === 0 ? (
                  <EmptyState title="No invoices yet" description="Invoices will appear here once your trial or billing cycle starts." />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/50 dark:text-slate-400">
                        <tr>
                          <th className="px-4 py-3">Invoice #</th>
                          <th className="px-4 py-3">Amount</th>
                          <th className="px-4 py-3">Status</th>
                          <th className="px-4 py-3">Reference</th>
                          <th className="px-4 py-3">Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                        {subSummary.invoices.map((inv: any) => (
                          <tr key={inv.id}>
                            <td className="px-4 py-3 font-mono text-xs font-medium text-slate-900 dark:text-slate-100">{inv.invoice_number}</td>
                            <td className="px-4 py-3 font-medium">{inv.currency} {inv.amount}</td>
                            <td className="px-4 py-3"><StatusBadge status={inv.status} /></td>
                            <td className="px-4 py-3 font-mono text-xs text-slate-500">{inv.gateway_ref || "—"}</td>
                            <td className="px-4 py-3 text-xs text-slate-500">{inv.notes || "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            </>
          ) : null}
        </div>
      )}

      {tab === "platform" && user?.is_super_admin && (
        <div className="space-y-6">
          {platformLoading ? (
            <Card className="p-5"><Skeleton className="h-24 w-full" /></Card>
          ) : platformOverview ? (
            <>
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
                <Card className="p-4">
                  <div className="text-xs text-slate-500">Organizations</div>
                  <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100">{platformOverview.total_organizations}</div>
                </Card>
                <Card className="p-4">
                  <div className="text-xs text-slate-500">Verified Businesses</div>
                  <div className="mt-1 text-xl font-bold text-emerald-600">{platformOverview.verified_businesses}</div>
                </Card>
                <Card className="p-4">
                  <div className="text-xs text-slate-500">Pending Review</div>
                  <div className="mt-1 text-xl font-bold text-amber-600">{platformOverview.pending_verifications}</div>
                </Card>
                <Card className="p-4">
                  <div className="text-xs text-slate-500">Active / Trial</div>
                  <div className="mt-1 text-xl font-bold text-blue-600">
                    {platformOverview.active_subscriptions} / {platformOverview.trial_subscriptions}
                  </div>
                </Card>
                <Card className="p-4">
                  <div className="text-xs text-slate-500">Estimated MRR</div>
                  <div className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100">BDT {platformOverview.estimated_mrr}</div>
                </Card>
              </div>

              <Card className="overflow-hidden">
                <div className="border-b border-slate-200 px-5 py-3 dark:border-slate-800">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Tenant Subscriptions & Business Verification</h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500 dark:bg-slate-800/50 dark:text-slate-400">
                      <tr>
                        <th className="px-4 py-3">Business</th>
                        <th className="px-4 py-3">Verification</th>
                        <th className="px-4 py-3">Plan & Status</th>
                        <th className="px-4 py-3">Usage (Loc/Slots/Staff)</th>
                        <th className="px-4 py-3">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                      {platformOverview.tenants.map((row: any) => (
                        <tr key={row.organization.id}>
                          <td className="px-4 py-3">
                            <div className="font-medium text-slate-900 dark:text-slate-100">{row.organization.name}</div>
                            <div className="text-xs text-slate-500">{row.organization.slug}</div>
                          </td>
                          <td className="px-4 py-3"><StatusBadge status={row.organization.verification_status} /></td>
                          <td className="px-4 py-3">
                            <div className="text-xs font-semibold">{row.plan?.name || "—"}</div>
                            {row.subscription && <StatusBadge status={row.subscription.status} />}
                          </td>
                          <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">
                            {row.usage.locations}/{row.limits.max_locations} loc • {row.usage.slots}/{row.limits.max_slots} slots • {row.usage.staff}/{row.limits.max_staff} staff
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1.5">
                              {row.organization.verification_status !== "VERIFIED" && (
                                <Button size="sm" onClick={() => verifyOrgMut.mutate({ orgId: row.organization.id, status: "VERIFIED" })}>
                                  Verify
                                </Button>
                              )}
                              {row.organization.verification_status !== "REJECTED" && (
                                <Button size="sm" variant="secondary" onClick={() => verifyOrgMut.mutate({ orgId: row.organization.id, status: "REJECTED" })}>
                                  Reject
                                </Button>
                              )}
                              {row.subscription?.status !== "EXPIRED" && (
                                <Button size="sm" variant="danger" onClick={() => expireOrgMut.mutate(row.organization.id)}>
                                  Expire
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

              <Card className="p-5">
                <h3 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">Create Configurable Subscription Plan</h3>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <Input placeholder="Plan Name" value={newPlan.name} onChange={(e) => setNewPlan({ ...newPlan, name: e.target.value })} />
                  <Input placeholder="Code (e.g. GROWTH)" value={newPlan.code} onChange={(e) => setNewPlan({ ...newPlan, code: e.target.value })} />
                  <Input placeholder="Monthly Price" value={newPlan.monthly_price} onChange={(e) => setNewPlan({ ...newPlan, monthly_price: e.target.value })} />
                  <Input placeholder="Trial Days" value={newPlan.trial_days} onChange={(e) => setNewPlan({ ...newPlan, trial_days: e.target.value })} />
                  <Input placeholder="Max Locations" value={newPlan.max_locations} onChange={(e) => setNewPlan({ ...newPlan, max_locations: e.target.value })} />
                  <Input placeholder="Max Slots" value={newPlan.max_slots} onChange={(e) => setNewPlan({ ...newPlan, max_slots: e.target.value })} />
                  <Input placeholder="Max Staff" value={newPlan.max_staff} onChange={(e) => setNewPlan({ ...newPlan, max_staff: e.target.value })} />
                  <Input placeholder="Max Devices" value={newPlan.max_devices} onChange={(e) => setNewPlan({ ...newPlan, max_devices: e.target.value })} />
                </div>
                <Button className="mt-3" onClick={() => createPlanMut.mutate()} disabled={createPlanMut.isPending}>
                  Create Plan
                </Button>
              </Card>
            </>
          ) : null}
        </div>
      )}
    </div>
  );
}
