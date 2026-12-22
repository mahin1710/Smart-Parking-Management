import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/app/AuthContext";
import { ThemeProvider } from "@/app/ThemeContext";
import { ToastProvider } from "@/components/Toast";
import { AppShell } from "@/components/AppShell";
import { LoginPage } from "@/features/auth/LoginPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { LocationsPage } from "@/features/locations/LocationsPage";
import { BookParkingPage } from "@/features/reservations/BookParkingPage";
import { ReservationsPage } from "@/features/reservations/ReservationsPage";
import { GateConsolePage } from "@/features/gate/GateConsolePage";
import { PaymentsPage } from "@/features/payments/PaymentsPage";
import { HardwarePage } from "@/features/hardware/HardwarePage";
import { AnalyticsPage } from "@/features/analytics/AnalyticsPage";
import { AdminPage } from "@/features/admin/AdminPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: React.ReactNode;
  allowedRoles?: string[];
}) {
  const { user, activeRole, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Restoring secure session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (
    allowedRoles &&
    !user.is_super_admin &&
    activeRole !== "PLATFORM_SUPER_ADMIN" &&
    (!activeRole || !allowedRoles.includes(activeRole))
  ) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center p-6">
        <div className="max-w-md rounded-xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Access Restricted</h2>
          <p className="mt-2 text-sm text-slate-600">
            Your role ({activeRole || "Unknown"}) does not have permission to view this module.
          </p>
          <a
            href="/"
            className="mt-4 inline-flex items-center rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
          >
            Return to Dashboard
          </a>
        </div>
      </div>
    );
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <AppShell />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="locations" element={<LocationsPage />} />
              <Route
                path="book"
                element={
                  <ProtectedRoute allowedRoles={["CUSTOMER", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN"]}>
                    <BookParkingPage />
                  </ProtectedRoute>
                }
              />
              <Route path="reservations" element={<ReservationsPage />} />
              <Route
                path="gate"
                element={
                  <ProtectedRoute
                    allowedRoles={[
                      "PARKING_BUSINESS_OWNER",
                      "ORGANIZATION_ADMIN",
                      "LOCATION_MANAGER",
                      "GATE_OPERATOR",
                      "SECURITY_STAFF",
                    ]}
                  >
                    <GateConsolePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="payments"
                element={
                  <ProtectedRoute
                    allowedRoles={[
                      "PARKING_BUSINESS_OWNER",
                      "ORGANIZATION_ADMIN",
                      "FINANCE_MANAGER",
                      "LOCATION_MANAGER",
                      "GATE_OPERATOR",
                      "CUSTOMER",
                    ]}
                  >
                    <PaymentsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="hardware"
                element={
                  <ProtectedRoute
                    allowedRoles={[
                      "PARKING_BUSINESS_OWNER",
                      "ORGANIZATION_ADMIN",
                      "LOCATION_MANAGER",
                      "GATE_OPERATOR",
                      "SECURITY_STAFF",
                    ]}
                  >
                    <HardwarePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="analytics"
                element={
                  <ProtectedRoute
                    allowedRoles={[
                      "PARKING_BUSINESS_OWNER",
                      "ORGANIZATION_ADMIN",
                      "LOCATION_MANAGER",
                      "FINANCE_MANAGER",
                    ]}
                  >
                    <AnalyticsPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="admin"
                element={
                  <ProtectedRoute
                    allowedRoles={[
                      "PARKING_BUSINESS_OWNER",
                      "ORGANIZATION_ADMIN",
                      "FINANCE_MANAGER",
                      "SECURITY_STAFF",
                    ]}
                  >
                    <AdminPage />
                  </ProtectedRoute>
                }
              />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}
