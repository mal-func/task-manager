import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import type { PropsWithChildren, ReactElement } from "react";

import { AuthContext } from "@/auth/context/AuthContext";
import type { AuthContextValue } from "@/auth/context/AuthContext";
import type { User } from "@/auth/types";
import { ThemeProvider } from "@/app/shell/theme";

vi.mock("@/features/hierarchy/hierarchyApi", () => ({
  hierarchyApi: {
    getGraph: vi.fn().mockResolvedValue({ nodes: [], relationships: [], sessions: [] }),
  },
}));

vi.mock("@/features/tracking/PlanningTrackingWorkspace", () => ({
  default: () => <p>Tracking Workspace</p>,
}));

vi.mock("@/features/timeline/api/timelineApi", () => ({
  timelineApi: {
    actual: vi.fn().mockResolvedValue({
      from: "2026-12-07", to: "2026-12-14", serverNow: "2026-12-08T10:00:00Z",
      intervals: [], pausedIntervals: [], unassignedIntervals: [], events: [],
    }),
    planned: vi.fn().mockResolvedValue({
      from: "2026-12-07", to: "2026-12-14", items: [], unscheduled: [],
    }),
  },
}));

vi.mock("@/features/timeline/TimelineView", () => ({
  TimelineView: () => <p>Global Timeline</p>,
}));

vi.mock("@/features/dashboard/api/geoDataApi", () => ({
  geoDataApi: {
    listIndiaDistricts: vi.fn().mockResolvedValue({ type: "FeatureCollection", features: [] }),
    listIndiaMask: vi.fn().mockResolvedValue({ type: "FeatureCollection", features: [] }),
    listStateMetrics: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock("@/features/users/api/userApi", () => ({
  userApi: { list: vi.fn().mockResolvedValue({ users: [], pagination: { limit: 20, offset: 0, total: 0 } }) },
}));

const { protectedRoutes } = await import("./protectedRoutes");

function renderAt(path: string, user: User | null) {
  const value: AuthContextValue = { user, isAuthenticated: user !== null, loading: false, login: async () => {}, logout: async () => {} };
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

  function Wrapper({ children }: PropsWithChildren): ReactElement {
    return (
      <QueryClientProvider client={queryClient}>
        <ThemeProvider>
          <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
        </ThemeProvider>
      </QueryClientProvider>
    );
  }

  const router = createMemoryRouter(
    [...protectedRoutes, { path: "/login", element: <p>Login Page</p> }, { path: "/forbidden", element: <p>Forbidden Page</p> }],
    { initialEntries: [path] },
  );

  return render(<Wrapper><RouterProvider router={router} /></Wrapper>);
}

const plainUser: User = { id: "u1", name: "Test", email: "t@example.com", roles: ["user"], permissions: [] };
const managerUser: User = { id: "u2", name: "Manager", email: "m@example.com", roles: ["manager"], permissions: ["users:read"] };

describe("protectedRoutes", () => {
  it("redirects an unauthenticated visitor away from a protected route to /login", async () => {
    renderAt("/dashboard", null);
    expect(await screen.findByText("Login Page")).toBeInTheDocument();
  });

  it("lets any authenticated user reach the PerOSna Home workspace without an extra permission requirement", async () => {
    renderAt("/dashboard", plainUser);
    expect(await screen.findByRole("heading", { name: "What are you spending time on?" })).toBeInTheDocument();
  });

  it("registers the tracking workspace as an authenticated route", async () => {
    renderAt("/tracking", plainUser);
    expect(await screen.findByText("Tracking Workspace")).toBeInTheDocument();
  });

  it("registers the global timeline as an authenticated route", async () => {
    renderAt("/timeline", plainUser);
    expect(await screen.findByText("Global Timeline")).toBeInTheDocument();
  });

  it("blocks a permission-gated module (users) for an authenticated user who lacks the permission", async () => {
    renderAt("/users", plainUser);
    expect(await screen.findByText("Forbidden Page")).toBeInTheDocument();
  });

  it("allows a permission-gated module (users) for a user who has the required permission", async () => {
    renderAt("/users", managerUser);
    expect(await screen.findByRole("heading", { name: "Users" })).toBeInTheDocument();
  });
});
