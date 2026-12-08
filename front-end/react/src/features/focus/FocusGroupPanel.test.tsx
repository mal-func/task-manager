import { describe,expect,it,vi } from "vitest";
import { fireEvent,render,screen } from "@testing-library/react";
import { FocusGroupPanel } from "./FocusGroupPanel";
import type { TrackingState } from "../tracking/contracts";
const state:TrackingState={serverNow:"2026-12-07T12:00:00Z",focusGroup:{id:"g",title:"Research",status:"open",createdAt:"2026-12-07T10:00:00Z",closedAt:null,sessionIds:["a","b"]},sessions:[
{id:"a",nodeId:"n1",title:"Reading",status:"focus",startedAt:"2026-12-07T11:00:00Z",endedAt:null,currentStateSince:"2026-12-07T11:00:00Z",focusGroupId:"g",createdAt:"2026-12-07T11:00:00Z"},
{id:"b",nodeId:"n2",title:"Coding",status:"focus",startedAt:"2026-12-07T11:30:00Z",endedAt:null,currentStateSince:"2026-12-07T11:30:00Z",focusGroupId:"g",createdAt:"2026-12-07T11:30:00Z"},
{id:"c",nodeId:null,title:"Music",status:"background",startedAt:"2026-12-07T10:00:00Z",endedAt:null,currentStateSince:"2026-12-07T10:00:00Z",focusGroupId:null,createdAt:"2026-12-07T10:00:00Z"}]};
const callbacks={onStart:vi.fn(),onPause:vi.fn(),onResume:vi.fn(),onSetMode:vi.fn(),onComplete:vi.fn(),onCreateGroup:vi.fn(),onCloseGroup:vi.fn(),onAddToGroup:vi.fn(),onRemoveFromGroup:vi.fn(),onReview:vi.fn()};
describe("FocusGroupPanel",()=>{
 it("shows multiple focus sessions and a background session concurrently",()=>{render(<FocusGroupPanel state={state} {...callbacks}/>);expect(screen.getByText("Reading")).toBeInTheDocument();expect(screen.getByText("Coding")).toBeInTheDocument();expect(screen.getByText("Music")).toBeInTheDocument();});
 it("starts an additional session without switching off existing focus sessions",()=>{render(<FocusGroupPanel state={state} {...callbacks}/>);fireEvent.change(screen.getByLabelText("Activity to track"),{target:{value:"Writing"}});fireEvent.click(screen.getByRole("button",{name:/start session/i}));expect(callbacks.onStart).toHaveBeenCalledWith("Writing","focus");});
 it("does not offer Background sessions as focus-group members",()=>{render(<FocusGroupPanel state={state} {...callbacks}/>);expect(screen.queryByRole("button",{name:"Add Music to focus group"})).not.toBeInTheDocument();});
 it("does not offer paused sessions as focus-group members",()=>{render(<FocusGroupPanel state={{...state,sessions:[...state.sessions,{...state.sessions[0],id:"paused",title:"Notes",status:"paused"}]}} {...callbacks}/>);expect(screen.queryByRole("button",{name:"Add Notes to focus group"})).not.toBeInTheDocument();});
 it("exposes only backend-flagged sessions for inactivity review",()=>{render(<FocusGroupPanel state={{...state,sessions:[{...state.sessions[0],inactivityReviewRecommended:true}]}} {...callbacks}/>);fireEvent.click(screen.getByRole("button",{name:"Review sessions"}));expect(screen.getByText(/1 long-running session/)).toBeInTheDocument();});
});
