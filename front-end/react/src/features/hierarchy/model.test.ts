import { describe, expect, it } from "vitest";
import { breadcrumbFor, childrenOf, descendantsOf, isSupportedEngagementRecord, latestEngagements, parentOf, searchNodes, unclassifiedNodes } from "./model";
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
    { id: "r2", sourceId: "activity", targetId: "area", type: "part of" },
  ],
  sessions: [{ id: "s1", nodeId: "activity", title: "Read paper", startedAt: "2026-02-01T10:00:00Z", endedAt: "2026-02-01T11:00:00Z" }],
};

describe("hierarchy model", () => {
  it("resolves direct children and descendant membership through part-of edges", () => {
    expect(childrenOf("area", graph.relationships, graph.nodes).map((node) => node.id)).toEqual(["subject", "activity"]);
    expect([...descendantsOf("area", graph.relationships, graph.nodes)]).toEqual(["area", "subject", "activity"]);
  });

  it("keeps Activities, Subjects and Pursuits as peers under Life Areas", () => {
    expect(childrenOf("area", graph.relationships, graph.nodes).map((node) => node.type)).toEqual(["subject", "activity"]);
    expect(childrenOf("subject", graph.relationships, graph.nodes)).toEqual([]);
    expect(parentOf(graph.nodes[2], graph.relationships, graph.nodes)?.id).toBe("area");
  });

  it("places Pursuits at the second level and Actions/Tasks below Activities", () => {
    const pursuit = { ...graph.nodes[1], id: "pursuit", type: "pursuit", title: "Emotion regulation" };
    const action = { ...graph.nodes[2], id: "action", type: "action", title: "Annotate paper" };
    const task = { ...graph.nodes[2], id: "task", type: "task", title: "Draft notes" };
    const expanded = {
      ...graph,
      nodes: [...graph.nodes, pursuit, action, task],
      relationships: [
        ...graph.relationships,
        { id: "r3", sourceId: pursuit.id, targetId: "area", type: "part of" },
        { id: "r4", sourceId: action.id, targetId: "activity", type: "part of" },
        { id: "r5", sourceId: task.id, targetId: "activity", type: "part of" },
      ],
    };
    expect(parentOf(pursuit, expanded.relationships, expanded.nodes)?.id).toBe("area");
    expect(parentOf(action, expanded.relationships, expanded.nodes)?.id).toBe("activity");
    expect(childrenOf("activity", expanded.relationships, expanded.nodes).map((node) => node.type)).toEqual(["action", "task"]);
  });

  it("does not treat cross-links or invalid parent types as hierarchy relationships", () => {
    const crossLinked = {
      ...graph,
      relationships: [...graph.relationships, { id: "cross", sourceId: "activity", targetId: "subject", type: "related to" }],
    };
    expect(parentOf(crossLinked.nodes[2], crossLinked.relationships, crossLinked.nodes)?.id).toBe("area");
    expect([...descendantsOf("subject", crossLinked.relationships, crossLinked.nodes)]).toEqual(["subject"]);
    const invalidParent = {
      ...graph,
      relationships: [{ id: "invalid", sourceId: "activity", targetId: "subject", type: "part of" }],
    };
    expect(parentOf(invalidParent.nodes[2], invalidParent.relationships, invalidParent.nodes)).toBeNull();
    expect(unclassifiedNodes(invalidParent).map((node) => node.id)).toContain("activity");
  });
  it("does not arbitrarily choose one parent when a child has multiple primary parents", () => {
    const secondArea = { ...graph.nodes[0], id: "area-2", title: "Software" };
    const multiParent = {
      ...graph,
      nodes: [...graph.nodes, secondArea],
      relationships: [...graph.relationships, { id: "r3", sourceId: "activity", targetId: "area-2", type: "part of" }],
    };
    expect(parentOf(multiParent.nodes[2], multiParent.relationships, multiParent.nodes)).toBeNull();
    expect(childrenOf("area", multiParent.relationships, multiParent.nodes).map((node) => node.id)).toEqual(["subject"]);
    expect([...descendantsOf("area", multiParent.relationships, multiParent.nodes)]).toEqual(["area", "subject"]);
    expect(unclassifiedNodes(multiParent).map((node) => node.id)).toContain("activity");
  });
  it("builds a root-to-node breadcrumb", () => {
    expect(breadcrumbFor(graph.nodes[2], graph).map((node) => node.title)).toEqual(["Research", "Read paper"]);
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
