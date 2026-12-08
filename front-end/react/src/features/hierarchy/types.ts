export type HierarchyNodeType = "life_area" | "activity" | "subject" | "pursuit" | "action" | "task" | "resource" | "note" | "idea" | "person" | "place" | "event" | "artifact" | "moment" | "topic" | "chapter" | "project" | "thing";
export interface HierarchyNode {
  id: string;
  type: HierarchyNodeType | string;
  title: string;
  description: string | null;
  properties: Record<string, unknown>;
  status: string | null;
  createdAt: string;
  updatedAt: string;
}
export interface HierarchyRelationship {
  id: string;
  sourceId: string;
  targetId: string;
  type: string;
  properties?: Record<string, unknown>;
  createdAt?: string;
}
export interface EngagementRecord {
  id: string;
  nodeId: string | null;
  title: string;
  startedAt: string;
  endedAt: string | null;
  createdAt?: string;
  notes?: string | null;
  nextStep?: string | null;
  contextBefore?: string | null;
  timerState?: "active" | "paused" | "break" | "completed";
  stateStartedAt?: string | null;
  accumulatedSeconds?: number;
  breakSeconds?: number;
  breakStartedAt?: string | null;
  status?: "focus" | "background" | "paused" | "completed";
  currentStateSince?: string | null;
  grossTrackedSeconds?: number;
  currentStateElapsedSeconds?: number;
  asOf?: string;
}
export interface HierarchyGraph {
  nodes: HierarchyNode[];
  relationships: HierarchyRelationship[];
  sessions: EngagementRecord[];
}
export type CreateNodeInput = {
  type: string;
  title: string;
  description?: string;
  properties?: Record<string, unknown>;
  status?: string | null;
};
