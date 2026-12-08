import { ArrowRight, Compass, Clock3, Layers3, Sparkles } from "lucide-react";
import type { EngagementRecord, HierarchyGraph, HierarchyNode } from "@/features/hierarchy/types";
import { childrenOf, descendantsOf, isSupportedEngagementRecord, latestEngagements, lifeAreas } from "@/features/hierarchy/model";

function durationLabel(seconds: number): string {
  const minutes = Math.round(Math.max(0, seconds) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
}

function sessionStateLabel(session: EngagementRecord): string {
  if (session.status === "focus") return "Focus";
  if (session.status === "background") return "Background";
  if (session.status === "paused") return "Paused";
  if (session.status === "completed") return "Completed";
  if (session.timerState === "paused") return "Paused (legacy)";
  if (session.timerState === "break") return "Break (legacy)";
  if (session.timerState === "active") return "Active (legacy)";
  if (session.timerState === "completed" && !session.endedAt) return "Tracking details unavailable";
  return session.endedAt ? "Completed" : "State unavailable";
}

function sessionDurationLabel(session: EngagementRecord): string | null {
  // Only a segment-derived duration from the tracking read model is authoritative.
  const gross = typeof session.grossTrackedSeconds === "number" && Number.isFinite(session.grossTrackedSeconds)
    ? `${durationLabel(session.grossTrackedSeconds)} gross tracked`
    : null;
  // The tracking state endpoint reports time in the current Focus/Background
  // state, not the session's total. Never extrapolate across prior pauses/modes.
  const currentState = (session.status === "focus" || session.status === "background") &&
    typeof session.currentStateElapsedSeconds === "number" &&
    Number.isFinite(session.currentStateElapsedSeconds)
      ? `${durationLabel(session.currentStateElapsedSeconds)} in current ${session.status === "focus" ? "Focus" : "Background"} state`
      : null;
  return [gross, currentState].filter(Boolean).join(" · ") || null;
}

function areaUsage(area: HierarchyNode, graph: HierarchyGraph) {
  const ids = descendantsOf(area.id, graph.relationships);
  const sessions = graph.sessions.filter((session) =>
    session.nodeId && ids.has(session.nodeId) && isSupportedEngagementRecord(session)
  );
  return {
    sessions: sessions.length,
    latest: sessions.reduce((max, item) => Math.max(max, Date.parse(item.startedAt)), 0),
  };
}

function relativeTime(timestamp: number): string {
  if (!timestamp) return "No recorded sessions yet";
  const days = Math.floor((Date.now() - timestamp) / 86_400_000);
  if (days <= 0) return "Engaged today";
  if (days === 1) return "Last engaged yesterday";
  if (days < 30) return `Last engaged ${days} days ago`;
  return `Last engaged ${Math.floor(days / 30)} months ago`;
}

export interface HomePageProps {
  graph: HierarchyGraph;
  onExplore: (node?: HierarchyNode) => void;
  onCreate: (type: "life_area" | "subject" | "activity" | "action", parent?: HierarchyNode) => void;
}

function ongoingDurationLabel(session: EngagementRecord): string {
  return `${durationLabel(elapsedSeconds(session, Date.now()))} tracked`;
}

export default function HomePage({ graph, onExplore, onCreate }: HomePageProps) {
  const areas = lifeAreas(graph);
  const recentlyEngaged = latestEngagements(graph).filter((node) => node.type === "activity" || node.type === "subject" || node.type === "pursuit").slice(0, 4);
  const areaStats = areas.map((area) => ({ area, usage: areaUsage(area, graph), children: childrenOf(area.id, graph.relationships, graph.nodes) }))
    .sort((a, b) => b.usage.latest - a.usage.latest);
  const latestSessions = graph.sessions.filter(isSupportedEngagementRecord).sort((a, b) => Date.parse(b.startedAt) - Date.parse(a.startedAt)).slice(0, 4);

  return (
    <div className="mx-auto max-w-7xl space-y-9 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[.16em] text-[#879381]">Your personal memory</p>
          <h1 className="mt-2 font-[Manrope] text-3xl font-bold tracking-tight text-[#303a32]">What are you spending time on?</h1>
          <p className="mt-2 max-w-xl text-sm text-[#899187]">Your pursuits, activities and unfinished work, kept in context.</p>
        </div>
        <button onClick={() => onCreate("activity")} className="inline-flex h-10 items-center gap-2 rounded-lg bg-[#506b59] px-4 text-sm font-semibold text-white hover:bg-[#405a48]">
          <Sparkles size={16}/> Capture something
        </button>
      </header>

      <section className="grid gap-3 sm:grid-cols-3" aria-label="Memory summary">
        {[
          { label: "Life areas", value: areas.length, icon: Compass },
          { label: "Activities and pursuits", value: graph.nodes.filter((node) => ["activity", "subject", "pursuit"].includes(node.type)).length, icon: Layers3 },
          { label: "Recorded sessions", value: graph.sessions.length, icon: Clock3 },
        ].map(({ label, value, icon: Icon }) => (
          <div key={label} className="flex items-center gap-4 rounded-xl border border-[#e8ece5] bg-white p-4 shadow-[0_3px_14px_#26342005]">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#eff3ed] text-[#60775f]"><Icon size={19}/></span>
            <span><span className="block text-xs text-[#92998f]">{label}</span><strong className="mt-1 block font-[Manrope] text-2xl text-[#303a32]">{value}</strong></span>
          </div>
        ))}
      </section>

      <section>
        <div className="mb-3 flex items-end justify-between">
          <div><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Continuity</p><h2 className="mt-1 font-[Manrope] text-xl font-bold text-[#303a32]">Recently engaged</h2></div>
          <button onClick={() => onExplore()} className="inline-flex items-center gap-1 text-xs font-semibold text-[#71836f]">Explore <ArrowRight size={14}/></button>
        </div>
        {recentlyEngaged.length ? <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {recentlyEngaged.map((node) => {
            const last = graph.sessions.filter((session) => session.nodeId === node.id).reduce((max, session) => Math.max(max, Date.parse(session.startedAt)), 0);
            const nextStep = typeof node.properties.nextStep === "string" ? node.properties.nextStep : "";
            const checkpoint = typeof node.properties.checkpoint === "string" ? node.properties.checkpoint : "";
            return <button key={node.id} onClick={() => onExplore(node)} className="group rounded-xl border border-[#e8ece5] bg-white p-4 text-left shadow-[0_3px_14px_#26342005] transition hover:-translate-y-0.5 hover:border-[#cbd7c8]">
              <span className="text-[9px] font-bold uppercase tracking-[.13em] text-[#8a9a85]">{node.type.replace("_", " ")}</span>
              <strong className="mt-2 block font-[Manrope] text-base text-[#303a32]">{node.title}</strong>
              <span className="mt-2 block text-xs text-[#899187]">{relativeTime(last)}</span>
              {(nextStep || checkpoint) && <span className="mt-3 block line-clamp-2 border-t border-[#f0f2ee] pt-3 text-xs leading-relaxed text-[#727d70]">{nextStep || checkpoint}</span>}
              <span className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-[#6e806b]">Restore context <ArrowRight size={13}/></span>
            </button>;
          })}
        </div> : <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white/70 p-6 text-sm text-[#899187]">Your recent sessions will appear here as you engage with activities.</div>}
      </section>

      <section>
        <div className="mb-3 flex items-end justify-between">
          <div><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Your structure</p><h2 className="mt-1 font-[Manrope] text-xl font-bold text-[#303a32]">Life areas</h2></div>
          <button onClick={() => onCreate("life_area")} className="text-xs font-semibold text-[#71836f]">+ Add area</button>
        </div>
        {areaStats.length ? <div className="overflow-hidden rounded-xl border border-[#e8ece5] bg-white">
          {areaStats.map(({ area, usage, children }) => <button key={area.id} onClick={() => onExplore(area)} className="flex w-full items-center gap-4 border-b border-[#f0f2ee] px-4 py-4 text-left last:border-0 hover:bg-[#fafbf9] sm:px-5">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[#eff3ed] text-[#60775f]"><Compass size={18}/></span>
            <span className="min-w-0 flex-1"><strong className="block text-sm font-semibold text-[#3a443b]">{area.title}</strong><span className="mt-1 block truncate text-xs text-[#92998f]">{area.description || `${children.length} direct items`}</span></span>
            <span className="hidden text-right sm:block"><strong className="block text-sm font-semibold text-[#596657]">{usage.sessions} {usage.sessions === 1 ? "session" : "sessions"} · unique time unavailable</strong><span className="text-[10px] text-[#92998f]">{relativeTime(usage.latest)}</span></span>
            <ArrowRight size={16} className="text-[#a3ab9f}"/>
          </button>)}
        </div> : <div className="rounded-xl border border-dashed border-[#dce3d9] bg-white p-7 text-center"><p className="text-sm text-[#899187]">Start with a broad area such as Research, Health, Software or Leisure.</p><button onClick={() => onCreate("life_area")} className="mt-3 rounded-lg bg-[#506b59] px-4 py-2 text-xs font-semibold text-white">Create your first life area</button></div>}
      </section>

      <section>
        <div className="mb-3"><p className="text-[10px] font-bold uppercase tracking-[.15em] text-[#9ba198]">Recent moments</p><h2 className="mt-1 font-[Manrope] text-xl font-bold text-[#303a32]">Latest engagement</h2></div>
        <div className="divide-y divide-[#f0f2ee] rounded-xl border border-[#e8ece5] bg-white">
          {latestSessions.length ? latestSessions.map((session) => {
            const node = graph.nodes.find((item) => item.id === session.nodeId);
            return <div key={session.id} className="flex items-start gap-3 px-4 py-3.5">
              <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-[#8aa18a]"/>
              <div className="min-w-0 flex-1"><p className="text-sm font-semibold text-[#3a443b]">{node?.title ?? session.title}</p><p className="mt-1 text-xs text-[#92998f]">{new Date(session.startedAt).toLocaleString()} · {sessionStateLabel(session)}</p>{session.notes && <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-[#727d70]">{session.notes}</p>}</div>
              {sessionDurationLabel(session) && <span className="shrink-0 text-xs font-medium text-[#71836f]">{sessionDurationLabel(session)}</span>}
            </div>;
          }) : <p className="p-5 text-sm text-[#92998f]">No engagement history recorded yet.</p>}
        </div>
      </section>
    </div>
  );
}
