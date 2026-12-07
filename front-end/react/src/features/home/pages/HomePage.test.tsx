import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import HomePage from "./HomePage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [
    { id: "area", type: "life_area", title: "Research", description: "Questions and ideas", properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
    { id: "activity", type: "activity", title: "Read a paper", description: null, properties: { checkpoint: "Section 2" }, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  ],
  relationships: [{ id: "r1", sourceId: "activity", targetId: "area", type: "part of" }],
  sessions: [{ id: "s1", nodeId: "activity", title: "Read a paper", startedAt: new Date(Date.now() - 10 * 60_000).toISOString(), endedAt: null, createdAt: "2026-01-01", timerState: "active", stateStartedAt: new Date(Date.now() - 10 * 60_000).toISOString(), accumulatedSeconds: 0 }],
};

describe("HomePage", () => {
  it("shows life-area summaries and actual recent engagement, including ongoing duration", () => {
    render(<HomePage graph={graph} onExplore={vi.fn()} onCreate={vi.fn()}/>);
    expect(screen.getByRole("heading", { name: "What are you spending time on?" })).toBeInTheDocument();
    expect(screen.getByText("Recently engaged")).toBeInTheDocument();
    expect(screen.getAllByText("Read a paper").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Research")).toBeInTheDocument();
    expect(screen.getByText(/1 session · \d+m focus tracked/)).toBeInTheDocument();
    expect(screen.getByText(/\d+m tracked/)).toBeInTheDocument();
  });
  it("opens a life area when its summary row is selected", () => {
    const onExplore = vi.fn();
    render(<HomePage graph={graph} onExplore={onExplore} onCreate={vi.fn()}/>);
    fireEvent.click(screen.getByRole("button", { name: /Research/ }));
    expect(onExplore).toHaveBeenCalledWith(graph.nodes[0]);
  });
});
