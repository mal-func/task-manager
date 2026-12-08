import { beforeEach,describe,expect,it,vi } from "vitest";

const mocks=vi.hoisted(()=>({get:vi.fn()}));
vi.mock("@/api/client/apiClient",()=>({apiClient:{get:mocks.get}}));

import { timelineApi } from "./api/timelineApi";

describe("timelineApi.actual",()=>{
 beforeEach(()=>{mocks.get.mockReset();mocks.get.mockResolvedValue({
  from:"2026-12-07T00:00:00Z",to:"2026-12-08T00:00:00Z",asOf:"2026-12-07T12:00:00Z",
  intervals:[],pausedIntervals:[],unassignedIntervals:[],events:[],
 });});
 it("forwards the selected IANA timezone while keeping range instants",async()=>{
  await timelineApi.actual({from:"2026-12-07",to:"2026-12-08",timezone:"Asia/Kolkata"});
  expect(mocks.get).toHaveBeenCalledWith("/timeline/actual",{
   from:"2026-12-07T00:00:00.000Z",
   to:"2026-12-08T00:00:00.000Z",
   timezone:"Asia/Kolkata",
  });
 });
});
