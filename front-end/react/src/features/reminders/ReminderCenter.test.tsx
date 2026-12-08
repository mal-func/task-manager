import { describe,expect,it,vi } from "vitest";
import { fireEvent,render,screen } from "@testing-library/react";
import { ReminderCenter } from "./ReminderCenter";
import type { Reminder } from "../tracking/contracts";
const reminders:Reminder[]=[{id:"r1",occurrenceId:"o1",scheduleId:null,taskTitle:"Read paper",parentTitle:"Research",fireAt:"2026-12-07T12:00:00Z",status:"due",snoozedUntil:null,durationSeconds:1800}];
describe("ReminderCenter",()=>{
 it("renders due reminder details and exposes all reminder actions",()=>{const actions={onStart:vi.fn(),onSnooze:vi.fn(),onReschedule:vi.fn(),onDismiss:vi.fn()};render(<ReminderCenter reminders={reminders} {...actions}/>);expect(screen.getByText("Read paper")).toBeInTheDocument();fireEvent.click(screen.getByRole("button",{name:"Snooze Read paper 10 minutes"}));expect(actions.onSnooze).toHaveBeenCalledWith("r1",10);fireEvent.click(screen.getByRole("button",{name:"Dismiss Read paper"}));expect(actions.onDismiss).toHaveBeenCalledWith("r1");});
 it("renders an empty state when no active reminders exist",()=>{render(<ReminderCenter reminders={[]} onStart={vi.fn()} onSnooze={vi.fn()} onReschedule={vi.fn()} onDismiss={vi.fn()}/>);expect(screen.getByText(/all caught up/i)).toBeInTheDocument();});
});
