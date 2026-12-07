import { describe,expect,it,vi } from "vitest";
import { fireEvent,render,screen } from "@testing-library/react";
import { RecurrenceForm } from "./RecurrenceForm";
describe("RecurrenceForm",()=>{
 it("requires at least one weekday for weekly recurrence",()=>{render(<RecurrenceForm nodeId="node-1" onSubmit={vi.fn()}/>);fireEvent.change(screen.getByLabelText("Repeat"),{target:{value:"weekly"}});expect(screen.getByRole("button",{name:"Save recurrence"})).toBeDisabled();fireEvent.click(screen.getByLabelText("Mon"));expect(screen.getByRole("button",{name:"Save recurrence"})).toBeEnabled();});
 it("submits recurrence timezone and individual weekdays",()=>{const onSubmit=vi.fn();render(<RecurrenceForm nodeId="node-1" timezone="Asia/Kolkata" onSubmit={onSubmit}/>);fireEvent.change(screen.getByLabelText("Repeat"),{target:{value:"weekly"}});fireEvent.click(screen.getByLabelText("Wed"));fireEvent.click(screen.getByRole("button",{name:"Save recurrence"}));expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({nodeId:"node-1",frequency:"weekly",byWeekday:[3],timezone:"Asia/Kolkata"}));});
});
