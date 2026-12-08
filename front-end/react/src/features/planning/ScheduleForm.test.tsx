import { describe,expect,it,vi } from "vitest";
import { fireEvent,render,screen } from "@testing-library/react";
import { ScheduleForm } from "./ScheduleForm";
describe("ScheduleForm",()=>{
 it("submits a time block for the selected hierarchy node",()=>{const onSubmit=vi.fn();render(<ScheduleForm nodeId="node-1" timezone="Asia/Kolkata" onSubmit={onSubmit}/>);fireEvent.change(screen.getByLabelText("Planned start"),{target:{value:"2026-12-08T09:00"}});fireEvent.change(screen.getByLabelText("Planned end"),{target:{value:"2026-12-08T10:00"}});fireEvent.click(screen.getByRole("button",{name:"Save schedule"}));expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({nodeId:"node-1",scheduleKind:"time_block",timezone:"Asia/Kolkata"}));});
 it("submits date-only boundaries for a planned period",()=>{const onSubmit=vi.fn();render(<ScheduleForm nodeId="node-1" onSubmit={onSubmit}/>);fireEvent.change(screen.getByLabelText("Schedule type"),{target:{value:"period"}});fireEvent.click(screen.getByLabelText("Date-only window"));fireEvent.change(screen.getByLabelText("Start date"),{target:{value:"2026-12-08"}});fireEvent.change(screen.getByLabelText("End date"),{target:{value:"2026-12-10"}});fireEvent.click(screen.getByRole("button",{name:"Save schedule"}));expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({scheduleKind:"period",plannedStartAt:null,plannedEndAt:null,plannedStartDate:"2026-12-08",plannedEndDate:"2026-12-10"}));});
 it("submits user-level date-only availability without a hierarchy node",()=>{
  const onSubmit=vi.fn();
  render(<ScheduleForm nodeId={null} onSubmit={onSubmit}/>);
  fireEvent.change(screen.getByLabelText("Schedule type"),{target:{value:"availability"}});
  fireEvent.click(screen.getByLabelText("Date-only window"));
  fireEvent.change(screen.getByLabelText("Start date"),{target:{value:"2026-12-08"}});
  fireEvent.change(screen.getByLabelText("End date"),{target:{value:"2026-12-10"}});
  fireEvent.click(screen.getByRole("button",{name:"Save schedule"}));
  expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({
   nodeId:null,scheduleKind:"availability",plannedStartAt:null,plannedEndAt:null,
   plannedStartDate:"2026-12-08",plannedEndDate:"2026-12-10",
   deadlineAt:null,targetDurationSeconds:null,
  }));
 });
 it("loads existing schedule values in edit mode",()=>{render(<ScheduleForm nodeId="node-1" initial={{id:"s",nodeId:"node-1",scheduleKind:"deadline",plannedStartAt:null,plannedEndAt:null,deadlineAt:"2026-12-09T12:00:00Z",targetDurationSeconds:null,timezone:"UTC"}} onSubmit={vi.fn()}/>);expect(screen.getByLabelText("Schedule type")).toHaveValue("deadline");});
});
