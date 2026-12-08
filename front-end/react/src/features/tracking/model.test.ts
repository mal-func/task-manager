import { describe,expect,it } from "vitest";
import { activeSessions,elapsedSeconds,formatDuration,sessionReviewCandidates } from "./model";
import type { TrackingSession } from "./contracts";
const make=(overrides:Partial<TrackingSession>={}):TrackingSession=>({id:"s1",nodeId:"n1",title:"Reading",status:"focus",startedAt:"2026-12-07T10:00:00Z",endedAt:null,currentStateSince:"2026-12-07T10:30:00Z",focusGroupId:"g1",createdAt:"2026-12-07T10:00:00Z",...overrides});
describe("tracking presentation model",()=>{
 it("derives a running timer from the current state timestamp",()=>expect(elapsedSeconds(make(),Date.parse("2026-12-07T11:00:00Z"))).toBe(1800));
 it("does not accrue time for paused or completed sessions without segments",()=>{expect(elapsedSeconds(make({status:"paused"}),Date.now())).toBe(0);expect(elapsedSeconds(make({status:"completed"}),Date.now())).toBe(0);});
 it("adds the current active state to closed historical segments",()=>{const segments=[{id:"a",sessionId:"s1",mode:"focus" as const,startedAt:"2026-12-07T10:00:00Z",endedAt:"2026-12-07T10:20:00Z"}];expect(elapsedSeconds(make({segments,currentStateSince:"2026-12-07T10:30:00Z"}),Date.parse("2026-12-07T10:45:00Z"))).toBe(2100);});
 it("retains completed and paused duration from closed historical segments",()=>{const segments=[{id:"a",sessionId:"s1",mode:"focus" as const,startedAt:"2026-12-07T10:00:00Z",endedAt:"2026-12-07T10:20:00Z"},{id:"b",sessionId:"s1",mode:"background" as const,startedAt:"2026-12-07T10:25:00Z",endedAt:"2026-12-07T10:30:00Z"}];expect(elapsedSeconds(make({status:"paused",segments}),Date.parse("2026-12-07T11:00:00Z"))).toBe(1500);expect(elapsedSeconds(make({status:"completed",segments}),Date.parse("2026-12-07T11:00:00Z"))).toBe(1500);});
 it("keeps concurrent sessions independently visible",()=>expect(activeSessions([make(),make({id:"s2",title:"Coding"})])).toHaveLength(2));
 it("uses the backend inactivity-review recommendation",()=>expect(sessionReviewCandidates([make({inactivityReviewRecommended:true}),make({id:"short",inactivityReviewRecommended:false})],Date.now())).toHaveLength(1));
 it("does not infer inactivity review from client elapsed time",()=>expect(sessionReviewCandidates([make({currentStateSince:"2020-01-01T00:00:00Z"})],Date.now())).toHaveLength(0));
 it("formats durations",()=>{expect(formatDuration(3661)).toBe("1h 01m");expect(formatDuration(65)).toBe("1m 05s");});
});
