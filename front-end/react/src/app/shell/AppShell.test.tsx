import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AppShell from "./AppShell";
import { useAuth } from "@/auth";

vi.mock("@/auth", () => ({ useAuth: vi.fn() }));

const mockedUseAuth = vi.mocked(useAuth);
const logout = vi.fn().mockResolvedValue(undefined);

function Location() {
  const location = useLocation();
  return <output aria-label="Current route">{location.pathname}</output>;
}

function renderShell(path = "/dashboard", permissions: string[] = []) {
  mockedUseAuth.mockReturnValue({
    user: { id: "user-1", name: "Test User", email: "test@example.com", roles: [], permissions },
    isAuthenticated: true,
    loading: false,
    login: vi.fn(),
    logout,
  });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<h1>Home workspace</h1>} />
          <Route path="/tracking" element={<h1>Tracking workspace</h1>} />
          <Route path="/timeline" element={<h1>Timeline workspace</h1>} />
          <Route path="/settings" element={<h1>Settings workspace</h1>} />
          <Route path="/users" element={<h1>Users workspace</h1>} />
        </Route>
        <Route path="/login" element={<h1>Login page</h1>} />
      </Routes>
      <Location />
    </MemoryRouter>,
  );
}

describe("AppShell", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    logout.mockResolvedValue(undefined);
  });

  it("exposes global Home, Tracking and Timeline navigation", () => {
    renderShell();
    expect(screen.getByRole("navigation", { name: "Primary navigation" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute("href", "/dashboard");
    expect(screen.getByRole("link", { name: "Tracking" })).toHaveAttribute("href", "/tracking");
    expect(screen.getByRole("link", { name: "Timeline" })).toHaveAttribute("href", "/timeline");
  });

  it("shows account details and settings", () => {
    renderShell("/tracking");
    fireEvent.click(screen.getByRole("button", { name: "Account menu" }));
    const menu = within(screen.getByRole("menu"));
    expect(menu.getByText("Test User")).toBeInTheDocument();
    expect(menu.getByText("test@example.com")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Settings" })).toHaveAttribute("href", "/settings");
    expect(screen.queryByRole("menuitem", { name: "Users" })).not.toBeInTheDocument();
  });

  it("shows role management only to users with the permission", () => {
    renderShell("/users", ["users:read"]);
    fireEvent.click(screen.getByRole("button", { name: "Account menu" }));
    expect(screen.getByRole("menuitem", { name: "Users" })).toHaveAttribute("href", "/users");
  });

  it("signs out and returns to login", async () => {
    renderShell("/tracking");
    fireEvent.click(screen.getByRole("button", { name: "Account menu" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Log out" }));
    expect(logout).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole("heading", { name: "Login page" })).toBeInTheDocument();
  });
});
