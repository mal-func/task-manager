import type { HierarchyGraph, HierarchyNode, HierarchyRelationship } from "./types";

const PARENT_TYPES = new Set(["part of", "contains"]);
export const SECOND_LEVEL_TYPES = new Set(["activity", "subject", "pursuit"]);
export const ACTION_TYPES = new Set(["action", "task"]);

function isPrimaryParentPair(child: HierarchyNode, parent: HierarchyNode): boolean {
  if (SECOND_LEVEL_TYPES.has(child.type)) return parent.type === "life_area";
  if (ACTION_TYPES.has(child.type)) return parent.type === "activity";
  return false;
}

function primaryParentsOf(node: HierarchyNode, relationships: HierarchyRelationship[], nodes: HierarchyNode[]): HierarchyNode[] {
  const parentIds = new Set(relationships.filter((edge) =>
    (edge.type === "part of" && edge.sourceId === node.id) ||
    (edge.type === "contains" && edge.targetId === node.id),
  ).map((edge) => edge.type === "part of" ? edge.targetId : edge.sourceId));
  return [...parentIds].map((id) => nodes.find((item) => item.id === id))
    .filter((parent): parent is HierarchyNode => parent !== undefined && isPrimaryParentPair(node, parent));
}

export function parentOf(node: HierarchyNode, relationships: HierarchyRelationship[], nodes: HierarchyNode[]): HierarchyNode | null {
  const parents = primaryParentsOf(node, relationships, nodes);
  // A malformed multi-parent record is not assigned arbitrarily to one branch.
  return parents.length === 1 ? parents[0] : null;
}

export function childrenOf(parentId: string, relationships: HierarchyRelationship[], nodes: HierarchyNode[]): HierarchyNode[] {
  const parent = nodes.find((node) => node.id === parentId);
  if (!parent) return [];
  const ids = new Set(relationships.filter((edge) =>
    (edge.type === "part of" && edge.targetId === parentId) ||
    (edge.type === "contains" && edge.sourceId === parentId),
  ).map((edge) => edge.type === "part of" ? edge.sourceId : edge.targetId));
  return [...ids].map((id) => nodes.find((node) => node.id === id))
    .filter((child): child is HierarchyNode => child !== undefined && parentOf(child, relationships, nodes)?.id === parent.id);
}

export function descendantsOf(parentId: string, relationships: HierarchyRelationship[], nodes: HierarchyNode[]): Set<string> {
  const found = new Set([parentId]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const edge of relationships) {
      if (!PARENT_TYPES.has(edge.type)) continue;
      const parentIdForEdge = edge.type === "part of" ? edge.targetId : edge.sourceId;
      const childId = edge.type === "part of" ? edge.sourceId : edge.targetId;
      if (!found.has(parentIdForEdge) || found.has(childId)) continue;
      const child = nodes.find((node) => node.id === childId);
      if (child && parentOf(child, relationships, nodes)?.id === parentIdForEdge) {
        found.add(childId);
        changed = true;
      }
    }
  }
  return found;
}

export function breadcrumbFor(node: HierarchyNode, graph: HierarchyGraph): HierarchyNode[] {
  const result = [node];
  let current = node;
  const seen = new Set([node.id]);
  while (true) {
    const parent = parentOf(current, graph.relationships, graph.nodes);
    if (!parent || seen.has(parent.id)) break;
    result.unshift(parent);
    seen.add(parent.id);
    current = parent;
  }
  return result;
}

export function lifeAreas(graph: HierarchyGraph): HierarchyNode[] {
  return graph.nodes.filter((node) => node.type === "life_area").sort((a, b) => a.title.localeCompare(b.title));
}

export function unclassifiedNodes(graph: HierarchyGraph): HierarchyNode[] {
  return graph.nodes.filter((node) => node.type !== "life_area" && !parentOf(node, graph.relationships, graph.nodes));
}

/**
 * The legacy memory projection marks new tracking sessions "completed" while
 * leaving endedAt null. Without the tracking-domain status those rows carry no
 * trustworthy state or duration and must not be treated as active/completed.
 */
export function isSupportedEngagementRecord(session: HierarchyGraph["sessions"][number]): boolean {
  return Boolean(session.status) || !(session.timerState === "completed" && session.endedAt == null);
}

export function latestEngagements(graph: HierarchyGraph): HierarchyNode[] {
  const latest = new Map<string, number>();
  for (const session of graph.sessions) {
    if (!isSupportedEngagementRecord(session)) continue;
    if (!session.nodeId) continue;
    const time = Date.parse(session.startedAt);
    if (Number.isFinite(time)) latest.set(session.nodeId, Math.max(latest.get(session.nodeId) ?? 0, time));
  }
  return [...latest.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([id]) => graph.nodes.find((node) => node.id === id))
    .filter((node): node is HierarchyNode => Boolean(node));
}

export function searchNodes(graph: HierarchyGraph, query: string, scopeId?: string): HierarchyNode[] {
  const term = query.trim().toLocaleLowerCase();
  if (!term) return [];
  const allowed = scopeId ? descendantsOf(scopeId, graph.relationships, graph.nodes) : null;
  return graph.nodes.filter((node) => {
    if (allowed && !allowed.has(node.id)) return false;
    const searchable = [node.title, node.description ?? "", node.type, String(node.properties.category ?? "")].join(" ").toLocaleLowerCase();
    return searchable.includes(term);
  }).sort((a, b) => a.title.localeCompare(b.title));
}
