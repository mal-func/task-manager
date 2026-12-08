import { useQuery } from "@tanstack/react-query";
import { hierarchyApi } from "./hierarchyApi";

export const HIERARCHY_QUERY_KEY = ["perosna", "hierarchy"] as const;

export function useHierarchy() {
  return useQuery({
    queryKey: HIERARCHY_QUERY_KEY,
    queryFn: hierarchyApi.getGraph,
    staleTime: 30_000,
  });
}
