import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/app/AuthContext";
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

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Restoring secure session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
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
              <Route path="book" element={<BookParkingPage />} />
              <Route path="reservations" element={<ReservationsPage />} />
              <Route path="gate" element={<GateConsolePage />} />
              <Route path="payments" element={<PaymentsPage />} />
              <Route path="hardware" element={<HardwarePage />} />
              <Route path="analytics" element={<AnalyticsPage />} />
              <Route path="admin" element={<AdminPage />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
