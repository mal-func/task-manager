import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ExplorePage from "./ExplorePage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [
    { id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
    { id: "subject", type: "subject", title: "Memory", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
    { id: "activity", type: "activity", title: "Read paper", description: "Working memory", properties: { checkpoint: "Section 2", nextStep: "Compare models" }, status: null, createdAt: "", updatedAt: "" },
  ],
  relationships: [
    { id: "r1", sourceId: "subject", targetId: "area", type: "part of" },
    { id: "r2", sourceId: "activity", targetId: "subject", type: "part of" },
  ],
  sessions: [
    { id: "s1", nodeId: "activity", title: "Read paper", startedAt: "2026-10-01T10:00:00Z", endedAt: "2026-10-01T11:00:00Z", accumulatedSeconds: 3600 },
    { id: "s2", nodeId: "activity", title: "Read paper", startedAt: new Date(Date.now() - 10 * 60_000).toISOString(), endedAt: null, createdAt: "2026-01-01", timerState: "active", stateStartedAt: new Date(Date.now() - 10 * 60_000).toISOString(), accumulatedSeconds: 0 },
    { id: "s3", nodeId: "activity", title: "Read paper", startedAt: "2026-10-02T10:00:00Z", endedAt: null, timerState: "paused", accumulatedSeconds: 1800 },
  ],
};

describe("ExplorePage", () => {
  it("drills down from a life area and exposes actual engagement chronology", () => {
    const onOpenNode = vi.fn();
    render(<ExplorePage graph={graph} onCreate={vi.fn()} onOpenNode={onOpenNode}/>);
    fireEvent.click(screen.getByRole("button", { name: /Research.*Open area/i }));
    expect(screen.getByRole("heading", { name: "Research" })).toBeInTheDocument();
    expect(screen.getAllByText("Read paper").length).toBeGreaterThan(0);
    expect(screen.getByText(/Actual engagement history/)).toBeInTheDocument();
    expect(screen.getByText("Focus tracked")).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("Search within Research…"), { target: { value: "paper" } });
    expect(screen.getByText("Research / Memory / Read paper")).toBeInTheDocument();
  });

  it("renders activity context, ongoing duration, and contextual action creation", () => {
    const onCreate = vi.fn();
    render(<ExplorePage graph={graph} initialNode={graph.nodes[2]} onCreate={onCreate}/>);
    expect(screen.getByText("Where you left off")).toBeInTheDocument();
    expect(screen.getByText("Compare models")).toBeInTheDocument();
    expect(screen.getByText(/\d+m tracked/)).toBeInTheDocument();
    expect(screen.getByText("Paused · 30m")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Activity summary" })).toHaveTextContent(/1h \d+m/);
    fireEvent.click(screen.getByRole("button", { name: /Add action/i }));
    expect(onCreate).toHaveBeenCalledWith("action", graph.nodes[2]);
  });

  it("offers a zoomable network view", () => {
    render(<ExplorePage graph={graph} initialNode={graph.nodes[0]} onCreate={vi.fn()}/>);
    fireEvent.click(screen.getByRole("button", { name: /Network/i }));
    expect(screen.getByText(/Connection view/)).toBeInTheDocument();
    expect(screen.getByText("Read paper")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  });
});
