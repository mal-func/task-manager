import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { timelineApi } from "./api/timelineApi";
import { TimelineView } from "./TimelineView";
import "../tracking/planning-tracking.css";

const isoDay = (date: Date) => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,"0")}-${String(date.getDate()).padStart(2,"0")}`;

export default function TimelinePage() {
  const [offset, setOffset] = useState(0);
  const navigate = useNavigate();
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const range = useMemo(() => {
    const start = new Date();
    start.setHours(0, 0, 0, 0);
    start.setDate(start.getDate() - start.getDay() + offset * 7);
    const end = new Date(start);
    end.setDate(end.getDate() + 7);
    return { from: isoDay(start), to: isoDay(end) };
  }, [offset]);

  const actual = useQuery({
    queryKey: ["perosna-global-timeline-actual", range.from, range.to, timezone],
    queryFn: () => timelineApi.actual({ ...range, timezone }),
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
  });
  const planned = useQuery({
    queryKey: ["perosna-global-timeline-planned", range.from, range.to],
    queryFn: () => timelineApi.planned({ ...range, includeUnscheduled: true }),
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
  });

  if (actual.isPending || planned.isPending) {
    return <div className="grid min-h-[60vh] place-items-center text-sm text-[#899187]">Reconstructing your timeline…</div>;
  }
  if (actual.isError || planned.isError || !actual.data || !planned.data) {
    return (
      <div className="mx-auto max-w-xl p-10 text-center">
        <h1 className="font-[Manrope] text-xl font-bold text-[#354137]">Timeline unavailable</h1>
        <p className="mt-2 text-sm text-[#92998f]">The actual or planned chronology could not be loaded.</p>
        <button
          onClick={() => { void actual.refetch(); void planned.refetch(); }}
          className="mt-4 rounded-lg bg-[#506b59] px-4 py-2 text-xs font-semibold text-white"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <main className="mx-auto min-h-[calc(100vh-4rem)] max-w-7xl px-5 py-8 sm:px-8">
      <TimelineView
        actual={actual.data}
        planned={planned.data}
        range={range}
        onNavigate={(delta) => setOffset(delta === 0 ? 0 : (value) => value + delta)}
        onOpenNode={(nodeId) => navigate(`/dashboard?nodeId=${encodeURIComponent(nodeId)}`)}
      />
    </main>
  );
}
