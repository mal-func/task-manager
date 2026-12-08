import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import HomePage from "./HomePage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const nodes = [
  { id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  { id: "activity", type: "activity", title: "Read a paper", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  { id: "write", type: "activity", title: "Write notes", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  { id: "review", type: "activity", title: "Review data", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  { id: "plan", type: "activity", title: "Plan experiment", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
];

const sessions = [
  { id: "focus", nodeId: "activity", title: "Read a paper", startedAt: "2026-12-08T10:00:00Z", endedAt: null, timerState: "completed" as const, status: "focus" as const, currentStateElapsedSeconds: 120, grossTrackedSeconds: 600 },
  { id: "background", nodeId: "write", title: "Write notes", startedAt: "2026-12-08T09:00:00Z", endedAt: null, timerState: "completed" as const, status: "background" as const, currentStateElapsedSeconds: 180, grossTrackedSeconds: 900 },
  { id: "paused", nodeId: "review", title: "Review data", startedAt: "2026-12-08T08:00:00Z", endedAt: null, timerState: "completed" as const, status: "paused" as const, grossTrackedSeconds: 300 },
  { id: "completed", nodeId: "plan", title: "Plan experiment", startedAt: "2026-12-08T07:00:00Z", endedAt: "2026-12-08T07:30:00Z", timerState: "completed" as const, status: "completed" as const, grossTrackedSeconds: 1800 },
];

const graph: HierarchyGraph = {
  nodes,
  relationships: nodes.slice(1).map((node, index) => ({ id: `r${index}`, sourceId: node.id, targetId: "area", type: "part of" })),
  sessions,
};

describe("HomePage tracking projection", () => {
  it("renders explicit Focus, Background, Paused and Completed states without treating legacy timerState as authoritative", () => {
    render(<HomePage graph={graph} onExplore={() => undefined} onCreate={() => undefined}/>);
    const history = screen.getByText("Latest engagement").parentElement?.nextElementSibling as HTMLElement;
    expect(within(history).getByText(/Focus$/)).toBeInTheDocument();
    expect(within(history).getByText(/Background$/)).toBeInTheDocument();
    expect(within(history).getByText(/Paused$/)).toBeInTheDocument();
    expect(within(history).getByText(/Completed$/)).toBeInTheDocument();
  });

  it("uses only authoritative gross durations or current-state elapsed time for ongoing sessions", () => {
    render(<HomePage graph={graph} onExplore={() => undefined} onCreate={() => undefined}/>);
    const history = screen.getByText("Latest engagement").parentElement?.nextElementSibling as HTMLElement;
    expect(within(history).getByText("10m gross tracked · 2m in current Focus state")).toBeInTheDocument();
    expect(within(history).getByText("15m gross tracked · 3m in current Background state")).toBeInTheDocument();
    expect(within(history).getByText("5m gross tracked")).toBeInTheDocument();
    expect(within(history).getByText("30m gross tracked")).toBeInTheDocument();
  });

  it("shows current-state duration separately when the tracking state is available but segment totals are not", () => {
    const withoutGross = { ...graph, sessions: graph.sessions.map((session) => session.id === "focus" ? { ...session, grossTrackedSeconds: undefined } : session) };
    render(<HomePage graph={withoutGross} onExplore={() => undefined} onCreate={() => undefined}/>);
    const history = screen.getByText("Latest engagement").parentElement?.nextElementSibling as HTMLElement;
    expect(within(history).getByText("2m in current Focus state")).toBeInTheDocument();
  });

  it("does not show inert completed legacy projections as active or include them in Life Area usage", () => {
    const inertProjection = { id: "legacy-projection", nodeId: "activity", title: "Read a paper", startedAt: "2026-12-08T11:00:00Z", endedAt: null, timerState: "completed" as const };
    render(<HomePage graph={{ ...graph, sessions: [...sessions, inertProjection] }} onExplore={() => undefined} onCreate={() => undefined}/>);
    const history = screen.getByText("Latest engagement").parentElement?.nextElementSibling as HTMLElement;
    expect(within(history).queryByText("Tracking details unavailable")).not.toBeInTheDocument();
    const areaRow = screen.getByRole("button", { name: /Research/ });
    expect(areaRow).toHaveTextContent("4 sessions · unique time unavailable");
  });

  it("does not sum overlapping Focus and Background intervals into a misleading Life Area total", () => {
    const overlapping: HierarchyGraph = {
      ...graph,
      sessions: [
        { id: "focus-overlap", nodeId: "activity", title: "Read a paper", startedAt: "2026-12-08T10:00:00Z", endedAt: "2026-12-08T10:30:00Z", status: "focus", grossTrackedSeconds: 1800 },
        { id: "background-overlap", nodeId: "write", title: "Write notes", startedAt: "2026-12-08T10:10:00Z", endedAt: "2026-12-08T10:40:00Z", status: "background", grossTrackedSeconds: 1800 },
      ],
    };
    render(<HomePage graph={overlapping} onExplore={() => undefined} onCreate={() => undefined}/>);
    const areaRow = screen.getByRole("button", { name: /Research/ });
    expect(areaRow).toHaveTextContent("2 sessions · unique time unavailable");
    expect(areaRow).not.toHaveTextContent("60m");
    expect(areaRow).not.toHaveTextContent("gross tracked");
  });
});
