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
    { id: "r2", sourceId: "activity", targetId: "area", type: "part of" },
  ],
  sessions: [
    { id: "s1", nodeId: "activity", title: "Read paper", startedAt: "2026-10-01T10:00:00Z", endedAt: "2026-10-01T11:00:00Z", status: "completed" as const, grossTrackedSeconds: 3600 },
    { id: "s2", nodeId: "activity", title: "Read paper", startedAt: new Date(Date.now() - 10 * 60_000).toISOString(), endedAt: null, createdAt: "2026-01-01", timerState: "active", status: "focus" as const, currentStateElapsedSeconds: 600 },
    { id: "s3", nodeId: "activity", title: "Read paper", startedAt: "2026-10-02T10:00:00Z", endedAt: null, timerState: "paused", status: "paused" as const, grossTrackedSeconds: 1800 },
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
    expect(screen.getByText("Gross tracked duration unavailable")).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("Search within Research…"), { target: { value: "paper" } });
    expect(screen.getByText("Research / Read paper")).toBeInTheDocument();
  });

  it("renders activity context, ongoing duration, and contextual action creation", () => {
    const onCreate = vi.fn();
    render(<ExplorePage graph={graph} initialNode={graph.nodes[2]} onCreate={onCreate}/>);
    expect(screen.getByText("Where you left off")).toBeInTheDocument();
    expect(screen.getByText("Compare models")).toBeInTheDocument();
    expect(screen.getByText("Focus · 10m in current focus state")).toBeInTheDocument();
    expect(screen.getByText("Paused · 30m gross tracked")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Activity summary" })).toHaveTextContent("Unavailable");
    fireEvent.click(screen.getByRole("button", { name: /Add action/i }));
    expect(onCreate).toHaveBeenCalledWith("action", graph.nodes[2]);
  });


  it("creates a new activity as a peer under the selected subject's life area", () => {
    const onCreate = vi.fn();
    render(<ExplorePage graph={graph} initialNode={graph.nodes[1]} onCreate={onCreate}/>);
    fireEvent.click(screen.getByRole("button", { name: "Add activity" }));
    expect(onCreate).toHaveBeenCalledWith("activity", graph.nodes[0]);
  });


  it("creates a Pursuit as a second-level peer under a Life Area", () => {
    const onCreate = vi.fn();
    render(<ExplorePage graph={graph} initialNode={graph.nodes[0]} onCreate={onCreate}/>);
    fireEvent.click(screen.getByRole("button", { name: "Add pursuit" }));
    expect(onCreate).toHaveBeenCalledWith("pursuit", graph.nodes[0]);
  });

  it("labels overlapping aggregate duration as gross, never unique elapsed time", () => {
    const overlapping: HierarchyGraph = {
      ...graph,
      sessions: [
        { id: "focus", nodeId: "activity", title: "Read paper", startedAt: "2026-10-01T10:00:00Z", endedAt: "2026-10-01T10:30:00Z", status: "focus", grossTrackedSeconds: 1800 },
        { id: "background", nodeId: "activity", title: "Read paper", startedAt: "2026-10-01T10:10:00Z", endedAt: "2026-10-01T10:40:00Z", status: "background", grossTrackedSeconds: 1800 },
      ],
    };
    render(<ExplorePage graph={overlapping} initialNode={graph.nodes[2]} onCreate={vi.fn()}/>);
    const summary = screen.getByRole("region", { name: "Activity summary" });
    expect(summary).toHaveTextContent("Gross tracked (overlaps counted)");
    expect(summary).toHaveTextContent("1h");
    expect(summary).not.toHaveTextContent("unique");
  });

  it("excludes inert legacy timer projections from chronology and summaries", () => {
    const withProjection = {
      ...graph,
      sessions: [...graph.sessions, {
        id: "projection", nodeId: "activity", title: "Read paper",
        startedAt: "2026-10-03T10:00:00Z", endedAt: null, timerState: "completed" as const,
      }],
    };
    render(<ExplorePage graph={withProjection} initialNode={graph.nodes[2]} onCreate={vi.fn()}/>);
    expect(screen.queryByText("Tracking details unavailable")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Activity summary" })).toHaveTextContent("Unavailable");
  });

  it("offers a zoomable network view", () => {
    render(<ExplorePage graph={graph} initialNode={graph.nodes[0]} onCreate={vi.fn()}/>);
    fireEvent.click(screen.getByRole("button", { name: /Network/i }));
    expect(screen.getByRole("group", { name: "Node-centered hierarchy network" })).toBeInTheDocument();
    expect(screen.getByText(/Node-centered network/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Research current node" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Memory open network" })).toBeInTheDocument();
    expect(screen.getByText("Read paper")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  });
});
