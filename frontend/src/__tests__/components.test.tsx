import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PriorityBadge, StatusBadge } from "@/components/ui/badge";
import { AppShell } from "@/components/layout/AppShell";
import LoginPage from "@/app/login/page";
import { AuthProvider } from "@/lib/auth";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/login",
}));

describe("SHIFT PILOT UI Components", () => {
  it("renders PriorityBadge with Critical and High styles", () => {
    render(
      <div>
        <PriorityBadge priority="Critical" />
        <PriorityBadge priority="High" />
      </div>
    );
    expect(screen.getByText("Critical")).toHaveClass("text-red-700");
    expect(screen.getByText("High")).toHaveClass("text-amber-800");
  });

  it("renders StatusBadge with Resolved green style", () => {
    render(<StatusBadge status="Resolved" />);
    expect(screen.getByText("Resolved")).toHaveClass("text-emerald-700");
  });

  it("renders LoginPage with email, password, and submit button", () => {
    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );
    expect(screen.getByText("SHIFT PILOT")).toBeInTheDocument();
    expect(screen.getByLabelText("Work Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign In" })).toBeInTheDocument();
  });

  it("prompts for authentication in AppShell when unauthenticated", () => {
    render(
      <AuthProvider>
        <AppShell title="Operations Dashboard">
          <div>Protected Content</div>
        </AppShell>
      </AuthProvider>
    );
    expect(screen.getByText("Authentication Required")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go to Login" })).toBeInTheDocument();
  });
});
