import { describe,expect,it,vi } from "vitest";
import { fireEvent,render,screen } from "@testing-library/react";
import { TimelineView } from "./TimelineView";
import type { ActualTimeline,PlanningTimeline } from "../tracking/contracts";
const actual:ActualTimeline={from:"2026-12-07",to:"2026-12-14",serverNow:"2026-12-07T12:00:00Z",intervals:[{id:"i1",sessionId:"s1",nodeId:"n1",nodeTitle:"Reading",mode:"focus",startedAt:"2026-12-07T10:00:00Z",endedAt:"2026-12-07T11:00:00Z"}],pausedIntervals:[{sessionId:"s2",startedAt:"2026-12-07T11:00:00Z",endedAt:"2026-12-07T11:15:00Z",kind:"pause"}],unassignedIntervals:[{startedAt:"2026-12-07T11:15:00Z",endedAt:"2026-12-07T11:30:00Z"}],events:[]};
const planned:PlanningTimeline={from:actual.from,to:actual.to,items:[{id:"p1",nodeId:"n2",title:"Write paper",itemType:"schedule",startAt:"2026-12-08T09:00:00Z",endAt:"2026-12-08T10:00:00Z",deadlineAt:null,status:"planned"}],unscheduled:[]};
describe("TimelineView",()=>{
 it("shows actual intervals with paused and unclassified elapsed time",()=>{render(<TimelineView actual={actual} planned={planned} range={{from:actual.from,to:actual.to}} onNavigate={vi.fn()}/>);expect(screen.getByText("Reading")).toBeInTheDocument();expect(screen.getByText("Paused and unclassified time")).toBeInTheDocument();expect(screen.getByText("Unclassified elapsed time")).toBeInTheDocument();});
 it("keeps planned chronology behind a separate presentation toggle",()=>{render(<TimelineView actual={actual} planned={planned} range={{from:actual.from,to:actual.to}} onNavigate={vi.fn()}/>);expect(screen.queryByText("Write paper")).not.toBeInTheDocument();fireEvent.click(screen.getByRole("button",{name:/planned/i}));expect(screen.getByText("Write paper")).toBeInTheDocument();expect(screen.queryByText("Reading")).not.toBeInTheDocument();});
});
