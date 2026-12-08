import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import WorkspacePage from "./WorkspacePage";
import { AuthContext, type AuthContextValue } from "@/auth/context";
import { useHierarchy } from "@/features/hierarchy/useHierarchy";

vi.mock("@/features/hierarchy/useHierarchy", () => ({ useHierarchy: vi.fn() }));

const mockedUseHierarchy = vi.mocked(useHierarchy);

function renderWorkspace() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const auth = {
    user: { id: "test-user", name: "Test User", email: "test@example.com", roles: [], permissions: [] },
    isAuthenticated: true,
    loading: false,
    login: vi.fn().mockResolvedValue(undefined),
    logout: vi.fn().mockResolvedValue(undefined),
  } as unknown as AuthContextValue;
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={auth}>
        <QueryClientProvider client={client}><WorkspacePage/></QueryClientProvider>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("WorkspacePage request states", () => {
  beforeEach(() => vi.clearAllMocks());

  it("renders a loading state while the hierarchy request is pending", () => {
    mockedUseHierarchy.mockReturnValue({
      data: undefined,
      error: null,
      isPending: true,
      isError: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useHierarchy>);
    renderWorkspace();
    expect(screen.getByText("Loading your memory…")).toBeInTheDocument();
  });

  it("renders a recoverable error state and retries the hierarchy request", () => {
    const refetch = vi.fn();
    mockedUseHierarchy.mockReturnValue({
      data: undefined,
      error: new Error("request failed"),
      isPending: false,
      isError: true,
      refetch,
    } as unknown as ReturnType<typeof useHierarchy>);
    renderWorkspace();
    expect(screen.getByRole("heading", { name: "Couldn't load your memory" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });
});
