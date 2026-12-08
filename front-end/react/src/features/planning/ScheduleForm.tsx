import { useState } from "react";
import type { Schedule } from "../tracking/contracts";
import type { ScheduleInput } from "./api/planningApi";

interface Props {
  nodeId: string | null;
  initial?: Schedule;
  timezone?: string;
  onSubmit: (input: ScheduleInput) => void;
  onCancel?: () => void;
  busy?: boolean;
}

const localInput = (value: string | null) => {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

export function ScheduleForm({
  nodeId,
  initial,
  timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  onSubmit,
  onCancel,
  busy = false,
}: Props) {
  const [kind, setKind] = useState<ScheduleInput["scheduleKind"]>(initial?.scheduleKind ?? "time_block");
  const [start, setStart] = useState(localInput(initial?.plannedStartAt ?? null));
  const [end, setEnd] = useState(localInput(initial?.plannedEndAt ?? null));
  const [deadline, setDeadline] = useState(localInput(initial?.deadlineAt ?? null));
  const [duration, setDuration] = useState(
    initial?.targetDurationSeconds ? String(Math.round(initial.targetDurationSeconds / 60)) : "",
  );
  const [dateOnly, setDateOnly] = useState(!!(initial?.plannedStartDate || initial?.plannedEndDate));
  const [startDate, setStartDate] = useState(initial?.plannedStartDate ?? new Date().toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState(
    initial?.plannedEndDate ?? new Date(Date.now() + 86_400_000).toISOString().slice(0, 10),
  );
  const usesDateBoundaries = (kind === "period" || kind === "availability") && dateOnly;
  const requiresNode = kind !== "availability";

  return (
    <form
      className="pt-form"
      onSubmit={(event) => {
        event.preventDefault();
        const iso = (value: string) => value ? new Date(value).toISOString() : null;
        onSubmit({
          nodeId: kind === "availability" ? null : nodeId,
          scheduleKind: kind,
          plannedStartAt: kind === "deadline" || usesDateBoundaries ? null : iso(start),
          plannedEndAt: kind === "deadline" || usesDateBoundaries ? null : iso(end),
          plannedStartDate: usesDateBoundaries ? startDate : null,
          plannedEndDate: usesDateBoundaries ? endDate || null : null,
          deadlineAt: kind === "deadline" ? iso(deadline) : null,
          targetDurationSeconds: kind === "availability" || !duration.trim()
            ? null
            : Math.max(0, Number(duration) * 60),
          timezone,
        });
      }}
    >
      <label>
        Schedule type
        <select value={kind} disabled={!!initial} onChange={(event) => setKind(event.target.value as ScheduleInput["scheduleKind"])}>
          <option value="time_block">Specific time block</option>
          <option value="period">Planned period</option>
          <option value="deadline">Deadline only</option>
          <option value="availability">My availability</option>
        </select>
      </label>

      {kind === "deadline" ? (
        <label>
          Deadline
          <input
            type="datetime-local"
            required
            value={deadline}
            onChange={(event) => setDeadline(event.target.value)}
          />
        </label>
      ) : (
        <>
          {(kind === "period" || kind === "availability") && (
            <label className="pt-date-only-toggle">
              <input type="checkbox" checked={dateOnly} onChange={(event) => setDateOnly(event.target.checked)} />
              Date-only window
            </label>
          )}
          {usesDateBoundaries ? (
            <div className="pt-form-grid">
              <label>
                Start date
                <input
                  type="date"
                  required
                  value={startDate}
                  onChange={(event) => setStartDate(event.target.value)}
                />
              </label>
              <label>
                End date
                <input
                  type="date"
                  required={kind === "availability"}
                  min={startDate}
                  value={endDate}
                  onChange={(event) => setEndDate(event.target.value)}
                />
              </label>
            </div>
          ) : (
            <div className="pt-form-grid">
              <label>
                Planned start
                <input
                  type="datetime-local"
                  required={kind === "time_block" || kind === "availability"}
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              </label>
              <label>
                Planned end
                <input
                  type="datetime-local"
                  required={kind === "time_block" || kind === "availability"}
                  min={start || undefined}
                  value={end}
                  onChange={(event) => setEnd(event.target.value)}
                />
              </label>
            </div>
          )}
        </>
      )}

      {kind !== "availability" && kind !== "deadline" && (
        <label>
          Target duration in minutes (optional)
          <input
            type="number"
            min="0"
            step="5"
            value={duration}
            onChange={(event) => setDuration(event.target.value)}
            placeholder="e.g. 45"
          />
        </label>
      )}
      {kind === "availability" && (
        <p className="pt-form-note">
          Availability is a user-level window, not a commitment. It is not attached to an activity and does not start tracking.
        </p>
      )}
      {requiresNode && !nodeId && (
        <p className="pt-form-note">Choose an activity or task above before saving this schedule.</p>
      )}
      <div className="pt-form-actions">
        <button className="pt-button pt-button-quiet" type="button" onClick={onCancel}>Cancel</button>
        <button className="pt-button pt-button-primary" type="submit" disabled={busy || (requiresNode && !nodeId)}>
          Save schedule
        </button>
      </div>
    </form>
  );
}
