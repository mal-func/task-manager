import { apiClient } from "@/api";
import type { CreateNodeInput, HierarchyGraph, HierarchyNode } from "./types";

/**
 * Compatibility adapter for the existing /memory/* API. The UI consumes the
 * shared hierarchy contract and can switch to the new domain endpoints without
 * changing its pages when those endpoints are available.
 */
export const hierarchyApi = {
  getGraph: () => apiClient.get<HierarchyGraph>("/memory/graph"),
  createNode: (payload: CreateNodeInput) => apiClient.post<{ node: HierarchyNode }>("/memory/nodes", payload),
  createRelationship: (payload: { source_id: string; target_id: string; type: string }) =>
    apiClient.post("/memory/relationships", payload),
  updateNode: (id: string, payload: Partial<Pick<HierarchyNode, "title" | "description" | "properties" | "status">>) =>
    apiClient.patch<{ node: HierarchyNode }>(`/memory/nodes/${id}`, payload),
  deleteNode: (id: string) => apiClient.delete(`/memory/nodes/${id}`),
};
