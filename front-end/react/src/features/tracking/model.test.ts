import { describe,expect,it } from "vitest";
import { activeSessions,elapsedSeconds,formatDuration,sessionReviewCandidates } from "./model";
import type { TrackingSession } from "./contracts";
const make=(overrides:Partial<TrackingSession>={}):TrackingSession=>({id:"s1",nodeId:"n1",title:"Reading",status:"focus",startedAt:"2026-12-07T10:00:00Z",endedAt:null,currentStateSince:"2026-12-07T10:30:00Z",focusGroupId:"g1",createdAt:"2026-12-07T10:00:00Z",...overrides});
describe("tracking presentation model",()=>{
 it("derives a running timer from the current state timestamp",()=>expect(elapsedSeconds(make(),Date.parse("2026-12-07T11:00:00Z"))).toBe(1800));
 it("does not advance paused or completed sessions",()=>{expect(elapsedSeconds(make({status:"paused"}),Date.now())).toBe(0);expect(elapsedSeconds(make({status:"completed"}),Date.now())).toBe(0);});
 it("uses recorded focus and background segments",()=>expect(elapsedSeconds(make({status:"paused",segments:[{id:"a",sessionId:"s1",mode:"focus",startedAt:"2026-12-07T10:00:00Z",endedAt:"2026-12-07T10:20:00Z"},{id:"b",sessionId:"s1",mode:"background",startedAt:"2026-12-07T10:25:00Z",endedAt:null}]}),Date.parse("2026-12-07T10:35:00Z"))).toBe(1800));
 it("keeps concurrent sessions independently visible",()=>expect(activeSessions([make(),make({id:"s2",title:"Coding"})])).toHaveLength(2));
 it("flags long-running sessions for review",()=>expect(sessionReviewCandidates([make({currentStateSince:"2026-12-07T05:00:00Z"}),make({id:"short",currentStateSince:"2026-12-07T10:00:00Z"})],Date.parse("2026-12-07T11:00:00Z"))).toHaveLength(1));
 it("formats durations",()=>{expect(formatDuration(3661)).toBe("1h 01m");expect(formatDuration(65)).toBe("1m 05s");});
});
