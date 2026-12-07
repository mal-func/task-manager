export type SessionStatus = "focus" | "background" | "paused" | "completed";
export type SessionMode = Extract<SessionStatus, "focus" | "background">;
export interface TrackingSegment { id:string; sessionId:string; mode:SessionMode; startedAt:string; endedAt:string|null; }
export interface TrackingSession { id:string; nodeId:string|null; title:string; status:SessionStatus; startedAt:string; endedAt:string|null; currentStateSince:string|null; focusGroupId:string|null; createdAt:string; segments?:TrackingSegment[]; }
export interface FocusGroup { id:string; title:string; status:"open"|"closed"; createdAt:string; closedAt:string|null; sessionIds:string[]; }
export interface TrackingMetrics { focusSeconds:number; backgroundSeconds:number; grossTrackedSeconds:number; uniqueElapsedSeconds:number; unassignedSeconds?:number; }
export interface TrackingState { serverNow:string; focusGroup:FocusGroup|null; sessions:TrackingSession[]; metrics?:TrackingMetrics; }
export interface Schedule { id:string; nodeId:string; nodeTitle?:string; nodeType?:string; plannedStartAt:string|null; plannedEndAt:string|null; deadlineAt:string|null; targetDurationSeconds:number|null; timezone:string; scheduleKind:"period"|"time_block"|"deadline"; }
export type OccurrenceStatus="pending"|"in_progress"|"completed"|"skipped"|"dismissed"|"overdue"|"rescheduled";
export interface RecurrenceRule { id:string; nodeId:string; nodeTitle?:string; frequency:"daily"|"weekly"|"monthly"|"custom"; interval:number; byWeekday:number[]; localTime:string|null; timezone:string; startDate:string; endDate:string|null; maxOccurrences:number|null; durationSeconds:number|null; reminderOffsetSeconds:number|null; status:"active"|"paused"|"ended"; }
export interface TaskOccurrence { id:string; recurrenceRuleId:string|null; nodeId:string; nodeTitle:string; scheduledStartAt:string|null; scheduledDate:string|null; scheduledEndAt:string|null; deadlineAt?:string|null; status:OccurrenceStatus; completedAt:string|null; rescheduledFromOccurrenceId:string|null; }
export interface Reminder { id:string; occurrenceId:string|null; scheduleId:string|null; taskTitle:string; parentTitle?:string|null; fireAt:string; status:"scheduled"|"due"|"delivered"|"snoozed"|"dismissed"|"cancelled"; snoozedUntil:string|null; durationSeconds?:number|null; }
export interface TimelineInterval { id:string; sessionId:string; nodeId:string|null; nodeTitle:string; breadcrumb?:string[]; mode:"focus"|"background"; startedAt:string; endedAt:string|null; }
export interface TimelineEvent { id:string; eventType:string; entityId:string; title:string; occurredAt:string; }
export interface ActualTimeline { from:string; to:string; serverNow:string; intervals:TimelineInterval[]; events:TimelineEvent[]; unassignedIntervals?:Array<{startedAt:string;endedAt:string}>; }
export interface PlannedTimelineItem { id:string; nodeId:string; title:string; itemType:"schedule"|"occurrence"|"deadline"; startAt:string|null; endAt:string|null; deadlineAt:string|null; status:string; recurrenceRuleId?:string|null; }
export interface PlanningTimeline { from:string; to:string; items:PlannedTimelineItem[]; unscheduled:Array<{id:string;nodeId:string;title:string;status:string}>; }
