import { describe, expect, it } from "vitest";
import { breadcrumbFor, childrenOf, descendantsOf, isSupportedEngagementRecord, latestEngagements, searchNodes, unclassifiedNodes } from "./model";
import type { HierarchyGraph } from "./types";

const graph: HierarchyGraph = {
  nodes: [
    { id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
    { id: "subject", type: "subject", title: "Memory", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
    { id: "activity", type: "activity", title: "Read paper", description: "Working memory paper", properties: { category: "reading" }, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
    { id: "loose", type: "idea", title: "Unsorted thought", description: null, properties: {}, status: null, createdAt: "2026-01-01", updatedAt: "2026-01-01" },
  ],
  relationships: [
    { id: "r1", sourceId: "subject", targetId: "area", type: "part of" },
    { id: "r2", sourceId: "activity", targetId: "subject", type: "part of" },
  ],
  sessions: [{ id: "s1", nodeId: "activity", title: "Read paper", startedAt: "2026-02-01T10:00:00Z", endedAt: "2026-02-01T11:00:00Z" }],
};

describe("hierarchy model", () => {
  it("resolves direct children and descendant membership through part-of edges", () => {
    expect(childrenOf("area", graph.relationships, graph.nodes).map((node) => node.id)).toEqual(["subject"]);
    expect([...descendantsOf("area", graph.relationships)]).toEqual(["area", "subject", "activity"]);
  });
  it("builds a root-to-node breadcrumb", () => {
    expect(breadcrumbFor(graph.nodes[2], graph).map((node) => node.title)).toEqual(["Research", "Memory", "Read paper"]);
  });
  it("keeps unclassified records out of the hierarchy overview", () => {
    expect(unclassifiedNodes(graph).map((node) => node.id)).toEqual(["loose"]);
  });
  it("searches descendants when a scope is provided", () => {
    expect(searchNodes(graph, "paper", "area").map((node) => node.id)).toEqual(["activity"]);
    expect(searchNodes(graph, "thought", "area")).toEqual([]);
  });
  it("ignores inert new-tracking legacy projections without a tracking status", () => {
    const legacyProjection = {
      id: "projection", nodeId: "activity", title: "Read paper",
      startedAt: "2026-12-08T10:00:00Z", endedAt: null, timerState: "completed" as const,
    };
    expect(isSupportedEngagementRecord(legacyProjection)).toBe(false);
    expect(latestEngagements({ ...graph, sessions: [legacyProjection] })).toEqual([]);
  });
  it("orders recently engaged nodes by session start rather than record creation", () => {
    const activity = graph.nodes.find((node) => node.id === "activity")!;
    const subject = graph.nodes.find((node) => node.id === "subject")!;
    const engagementGraph = {
      ...graph,
      nodes: [
        { ...activity, createdAt: "2026-12-01T00:00:00Z" },
        { ...subject, createdAt: "2026-01-01T00:00:00Z" },
      ],
      sessions: [
        { id: "older", nodeId: "activity", title: activity.title, startedAt: "2026-02-01T10:00:00Z", endedAt: "2026-02-01T11:00:00Z", createdAt: "2026-12-01T00:00:00Z" },
        { id: "newer", nodeId: "subject", title: subject.title, startedAt: "2026-03-01T10:00:00Z", endedAt: "2026-03-01T11:00:00Z", createdAt: "2026-01-01T00:00:00Z" },
      ],
    };
    expect(latestEngagements(engagementGraph).map((node) => node.id)).toEqual(["subject", "activity"]);
  });
});
