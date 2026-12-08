import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import PlanningTrackingWorkspace from "./PlanningTrackingWorkspace";
import { useHierarchy } from "@/features/hierarchy/useHierarchy";

const TRACKABLE_TYPES = new Set(["life_area", "activity", "subject", "pursuit", "action", "task"]);

export default function TrackingPage() {
  const hierarchy = useHierarchy();
  const navigate = useNavigate();
  const nodeOptions = useMemo(
    () => (hierarchy.data?.nodes ?? [])
      .filter((node) => TRACKABLE_TYPES.has(node.type))
      .map((node) => ({ id: node.id, title: node.title, type: node.type }))
      .sort((a, b) => a.title.localeCompare(b.title)),
    [hierarchy.data],
  );

  if (hierarchy.isPending) {
    return <div className="grid min-h-[60vh] place-items-center text-sm text-[#899187]">Loading your activities…</div>;
  }
  if (hierarchy.isError) {
    return (
      <div className="mx-auto max-w-xl p-10 text-center">
        <h1 className="font-[Manrope] text-xl font-bold text-[#354137]">Tracking is unavailable</h1>
        <p className="mt-2 text-sm text-[#92998f]">Your hierarchy could not be loaded. Retry before starting a session.</p>
        <button onClick={() => hierarchy.refetch()} className="mt-4 rounded-lg bg-[#506b59] px-4 py-2 text-xs font-semibold text-white">Retry</button>
      </div>
    );
  }

  return (
    <PlanningTrackingWorkspace
      nodeOptions={nodeOptions}
      onOpenNode={(nodeId) => navigate(`/dashboard?nodeId=${encodeURIComponent(nodeId)}`)}
    />
  );
}
