import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/app/AuthContext";
import { Button, Card, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";

interface PlanItem {
  id: string;
  name: string;
  code: string;
  monthly_price: string;
  max_locations: number;
  max_slots: number;
  max_staff: number;
  trial_days: number;
}

const DEMO_ACCOUNTS = [
  { label: "Owner (Dhaka Metro)", email: "owner@dhakametro.bd" },
  { label: "Gate Operator", email: "gate@dhakametro.bd" },
  { label: "Finance Manager", email: "finance@dhakametro.bd" },
  { label: "Customer", email: "customer@dhakametro.bd" },
  { label: "Super Admin", email: "superadmin@parkflow.io" },
];

export function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register" | "onboard" | "forgot" | "reset">("login");
  const [email, setEmail] = useState("owner@dhakametro.bd");
  const [password, setPassword] = useState("ParkFlow@2026!");
  const [fullName, setFullName] = useState("");
  const [orgSlug, setOrgSlug] = useState("dhaka-metro");
  const [businessName, setBusinessName] = useState("");
  const [city, setCity] = useState("Dhaka");
  const [contactPhone, setContactPhone] = useState("");
  const [planCode, setPlanCode] = useState("STARTER");
  const [startTrial, setStartTrial] = useState(true);
  const [plans, setPlans] = useState<PlanItem[]>([]);
  const [resetToken, setResetToken] = useState("");
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    api.get("/organizations/plans").then((r) => setPlans(r.data)).catch(() => {});
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfo(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
        navigate("/");
      } else if (mode === "register") {
        await register({ email, password, full_name: fullName, organization_slug: orgSlug });
        navigate("/");
      } else if (mode === "onboard") {
        await api.post("/organizations/onboard", {
          business_name: businessName,
          slug: orgSlug,
          owner_full_name: fullName,
          owner_email: email,
          owner_password: password,
          plan_code: planCode,
          city,
          contact_phone: contactPhone || undefined,
          start_trial: startTrial,
        });
        await login(email, password);
        navigate("/admin");
      } else if (mode === "forgot") {
        const res = await api.post("/auth/forgot-password", { email });
        const devTok = res.data?.dev_reset_token;
        setInfo(
          devTok
            ? `${res.data.message} (Dev token pre-filled below)`
            : res.data.message
        );
        if (devTok) {
          setResetToken(devTok);
          setMode("reset");
        }
      } else if (mode === "reset") {
        await api.post("/auth/reset-password", { token: resetToken, new_password: password });
        setInfo("Password reset successfully. Please sign in with your new password.");
        setMode("login");
      }
    } catch (err: any) {
      setError(err.response?.data?.detail?.message || err.response?.data?.detail || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-lg font-bold text-white shadow-sm">
            P
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">PARKFLOW</h1>
            <p className="text-xs text-slate-500">Commercial Smart Parking SaaS</p>
          </div>
        </div>

        <Card className="p-6">
          <div className="mb-6 flex rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`flex-1 rounded-md py-1.5 text-sm font-medium transition ${
                mode === "login" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 rounded-md py-1.5 text-sm font-medium transition ${
                mode === "register" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              Customer
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("onboard");
                setOrgSlug("");
                setEmail("");
                setPassword("");
              }}
              className={`flex-1 rounded-md py-1.5 text-sm font-medium transition ${
                mode === "onboard" ? "bg-white text-slate-900 shadow-sm" : "text-slate-600"
              }`}
            >
              Business
            </button>
          </div>

          {info && (
            <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
              {info}
            </div>
          )}

          {error && (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {(mode === "register" || mode === "onboard") && (
              <>
                {mode === "onboard" && (
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Business / Parking Operator Name</label>
                    <Input
                      value={businessName}
                      onChange={(e) => {
                        setBusinessName(e.target.value);
                        setOrgSlug(
                          e.target.value
                            .toLowerCase()
                            .replace(/[^a-z0-9]+/g, "-")
                            .replace(/^-|-$/g, "")
                        );
                      }}
                      required
                      placeholder="Metro Central Parking Ltd."
                    />
                  </div>
                )}
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    {mode === "onboard" ? "Owner Full Name" : "Full Name"}
                  </label>
                  <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required placeholder="Arif Chowdhury" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">Organization Slug</label>
                  <Input value={orgSlug} onChange={(e) => setOrgSlug(e.target.value)} required placeholder="metro-central" />
                </div>
                {mode === "onboard" && (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">City</label>
                        <Input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Dhaka" />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">Phone</label>
                        <Input value={contactPhone} onChange={(e) => setContactPhone(e.target.value)} placeholder="+88017..." />
                      </div>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700">Subscription Plan</label>
                      <Select value={planCode} onChange={(e) => setPlanCode(e.target.value)}>
                        {plans.length > 0 ? (
                          plans.map((p) => (
                            <option key={p.id} value={p.code}>
                              {p.name} — BDT {p.monthly_price}/mo ({p.max_locations} loc, {p.max_slots} slots, {p.max_staff} staff)
                            </option>
                          ))
                        ) : (
                          <>
                            <option value="STARTER">Starter</option>
                            <option value="BUSINESS">Business</option>
                            <option value="ENTERPRISE">Enterprise</option>
                          </>
                        )}
                      </Select>
                    </div>
                    <label className="flex items-center gap-2 text-xs text-slate-600">
                      <input
                        type="checkbox"
                        checked={startTrial}
                        onChange={(e) => setStartTrial(e.target.checked)}
                        className="rounded border-slate-300"
                      />
                      Start with 14-day free trial (no card required)
                    </label>
                  </>
                )}
              </>
            )}

            {mode === "reset" ? (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Reset Token</label>
                <Input value={resetToken} onChange={(e) => setResetToken(e.target.value)} required placeholder="Paste reset token" />
              </div>
            ) : (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Work or Personal Email</label>
                <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
              </div>
            )}

            {mode !== "forgot" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  {mode === "reset" ? "New Password" : "Password"}
                </label>
                <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
              </div>
            )}

            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting
                ? "Processing..."
                : mode === "login"
                  ? "Sign In to Workspace"
                  : mode === "register"
                    ? "Create Account"
                    : mode === "onboard"
                      ? "Register Business & Start Trial"
                    : mode === "forgot"
                      ? "Send Reset Link"
                      : "Reset Password"}
            </Button>

            <div className="flex items-center justify-between text-xs text-slate-500">
              {mode === "login" ? (
                <button type="button" onClick={() => setMode("forgot")} className="text-blue-600 hover:underline">
                  Forgot password?
                </button>
              ) : (
                <button type="button" onClick={() => setMode("login")} className="text-blue-600 hover:underline">
                  Back to Sign In
                </button>
              )}
              {mode === "forgot" && (
                <button type="button" onClick={() => setMode("reset")} className="text-blue-600 hover:underline">
                  Already have a token?
                </button>
              )}
            </div>
          </form>

          {mode === "login" && (
            <div className="mt-6 border-t border-slate-200 pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
                <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
                Quick-fill Seeded Demo Role (Password: ParkFlow@2026!)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    onClick={() => {
                      setEmail(acc.email);
                      setPassword("ParkFlow@2026!");
                    }}
                    className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                  >
                    {acc.label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
