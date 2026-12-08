import { useMemo, useState } from "react";
import { Activity, CalendarDays, ChevronLeft, ChevronRight, History } from "lucide-react";
import type { ActualTimeline, PlanningTimeline } from "../tracking/contracts";

interface Props {
  actual: ActualTimeline;
  planned: PlanningTimeline;
  range: { from: string; to: string };
  onNavigate: (offset: number) => void;
  onOpenNode?: (nodeId: string) => void;
}

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;
const asLocalMillis = (value: string) =>
  DATE_ONLY.test(value) ? new Date(`${value}T00:00:00`).getTime() : Date.parse(value);
const asLocalDay = (value: string) => new Date(`${value}T12:00:00`);
const labels = (from: string) =>
  Array.from({ length: 7 }, (_, index) => {
    const day = asLocalDay(from);
    day.setDate(day.getDate() + index);
    return day.toLocaleDateString([], { weekday: "short", day: "numeric" });
  });
const formatTime = (value: string, exclusiveDateEnd = false) => {
  if (DATE_ONLY.test(value)) {
    const day = asLocalDay(value);
    if (exclusiveDateEnd) day.setDate(day.getDate() - 1);
    return day.toLocaleDateString([], { month: "short", day: "numeric" });
  }
  return new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
};

export function TimelineView({ actual, planned, range, onNavigate, onOpenNode }: Props) {
  const [kind, setKind] = useState<"actual" | "planned">("actual");
  const days = useMemo(() => labels(range.from), [range.from]);
  const rangeStart = asLocalMillis(range.from);
  const rangeEnd = asLocalMillis(range.to);
  const span = rangeEnd - rangeStart;

  const intervals = actual.intervals.filter((interval) => {
    const start = Date.parse(interval.startedAt);
    const end = Date.parse(interval.endedAt ?? actual.serverNow);
    return start < rangeEnd && end > rangeStart;
  });
  const items = planned.items.filter((item) => {
    const startValue = item.startAt ?? item.deadlineAt;
    if (!startValue) return false;
    const start = asLocalMillis(startValue);
    const end = item.endAt ? asLocalMillis(item.endAt) : start;
    return start < rangeEnd && end >= rangeStart;
  });
  const position = (value: string) =>
    Math.max(0, Math.min(100, ((Date.parse(value) - rangeStart) / span) * 100));
  const lastDay = asLocalDay(range.to);
  lastDay.setDate(lastDay.getDate() - 1);

  return (
    <section className="pt-panel pt-timeline-panel">
      <header className="pt-panel-head">
        <div>
          <span className="pt-eyebrow">CHRONOLOGY</span>
          <h2>Timeline</h2>
          <p>Intended plans and actual engagement remain separate.</p>
        </div>
        <div className="pt-toggle">
          <button className={kind === "actual" ? "active" : ""} onClick={() => setKind("actual")}>
            <Activity size={14} />Actual
          </button>
          <button className={kind === "planned" ? "active" : ""} onClick={() => setKind("planned")}>
            <CalendarDays size={14} />Planned
          </button>
        </div>
      </header>

      <div className="pt-period-nav">
        <button className="pt-icon-button" aria-label="Previous week" onClick={() => onNavigate(-1)}>
          <ChevronLeft size={16} />
        </button>
        <b>
          {asLocalDay(range.from).toLocaleDateString([], { month: "short", day: "numeric" })}
          {" – "}
          {lastDay.toLocaleDateString([], { month: "short", day: "numeric" })}
        </b>
        <button className="pt-icon-button" aria-label="Next week" onClick={() => onNavigate(1)}>
          <ChevronRight size={16} />
        </button>
        <button className="pt-button pt-button-quiet" onClick={() => onNavigate(0)}>Today</button>
      </div>

      {kind === "actual" ? (
        <>
          <div className="pt-actual-axis">
            <div className="pt-axis-label">SESSION</div>
            <div className="pt-axis-days">{days.map((day) => <span key={day}>{day}</span>)}</div>
            {intervals.length ? intervals.map((interval) => {
              const start = position(interval.startedAt);
              const end = position(interval.endedAt ?? actual.serverNow);
              const width = Math.max(0.6, end - start);
              return (
                <div className="pt-axis-row" key={interval.id}>
                  <button
                    className="pt-axis-name"
                    disabled={!interval.nodeId}
                    onClick={() => { if (interval.nodeId) onOpenNode?.(interval.nodeId); }}
                  >
                    {interval.nodeTitle}
                    <small>{interval.mode}</small>
                  </button>
                  <div className="pt-axis-track">
                    <span
                      className={`pt-axis-bar ${interval.mode}`}
                      style={{ left: `${start}%`, width: `${width}%` }}
                      title={`${interval.nodeTitle}: ${new Date(interval.startedAt).toLocaleString()}`}
                    />
                  </div>
                  <span className="pt-axis-time">
                    {new Date(interval.startedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>
              );
            }) : <p className="pt-empty">No actual sessions in this period.</p>}
          </div>

          {actual.events.length > 0 && (
            <div className="pt-unscheduled">
              <h3><History size={14} /> Recent transitions</h3>
              {actual.events.map((event) => (
                <div key={event.id}>
                  <b>{event.title}</b>
                  <small>{new Date(event.occurredAt).toLocaleString()}</small>
                </div>
              ))}
            </div>
          )}

          {((actual.pausedIntervals?.length ?? 0) > 0 || (actual.unassignedIntervals?.length ?? 0) > 0) && (
            <div className="pt-unscheduled">
              <h3>Paused and unclassified time</h3>
              {(actual.pausedIntervals ?? []).map((interval, index) => (
                <div key={`paused-${interval.sessionId}-${index}`}>
                  <b>Paused session</b>
                  <small>
                    {new Date(interval.startedAt).toLocaleString()}
                    {" – "}
                    {interval.endedAt ? new Date(interval.endedAt).toLocaleString() : "Ongoing pause"}
                    {" · "}{interval.kind}
                  </small>
                </div>
              ))}
              {(actual.unassignedIntervals ?? []).map((interval, index) => (
                <div key={`unassigned-${index}`}>
                  <b>Unclassified elapsed time</b>
                  <small>
                    {new Date(interval.startedAt).toLocaleString()}
                    {" – "}
                    {new Date(interval.endedAt).toLocaleString()}
                  </small>
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="pt-timeline-list">
          {items.length ? items.map((item) => (
            <button
              className="pt-timeline-item"
              key={item.id}
              disabled={!item.nodeId}
              onClick={() => { if (item.nodeId) onOpenNode?.(item.nodeId); }}
            >
              <span className="pt-mode-dot planned" />
              <span className="pt-timeline-item-main">
                <b>{item.title}</b>
                <small>{item.itemType} · {item.status}</small>
              </span>
              <span className="pt-time-label">
                <CalendarDays size={12} />
                {item.startAt
                  ? `${formatTime(item.startAt)}${item.endAt ? ` – ${formatTime(item.endAt, DATE_ONLY.test(item.endAt))}` : ""}`
                  : item.deadlineAt ? `Due ${formatTime(item.deadlineAt)}` : "Date only"}
              </span>
              <span className="pt-mode-label planned">planned</span>
            </button>
          )) : <p className="pt-empty">No planned items in this period.</p>}
        </div>
      )}

      {kind === "planned" && planned.unscheduled.length > 0 && (
        <div className="pt-unscheduled">
          <h3>Unscheduled</h3>
          {planned.unscheduled.map((item) => (
            <div key={item.id}>
              <b>{item.title}</b>
              <small>{item.status}</small>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
