import { beforeEach,describe,expect,it,vi } from "vitest";
vi.mock("@/api/client/apiClient",()=>({apiClient:{get:vi.fn(),post:vi.fn(),patch:vi.fn()}}));
import { apiClient } from "@/api/client/apiClient";
import { recurrenceApi } from "./recurrenceApi";
beforeEach(()=>vi.clearAllMocks());
describe("recurrence API contract",()=>{
 it("sends the required Idempotency-Key header when creating rules",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({rule:{id:"r"}});
  await recurrenceApi.createRule({nodeId:"00000000-0000-0000-0000-000000000001",frequency:"weekly",interval:1,byWeekday:[0],localTime:"09:00",timezone:"Asia/Kolkata",startDate:"2026-12-07",endDate:null,maxOccurrences:null,durationSeconds:null,reminderOffsetSeconds:null});
  expect(apiClient.post).toHaveBeenCalledWith("/recurrence/rules",expect.objectContaining({frequency:"weekly",byWeekday:[0]}),{headers:{"Idempotency-Key":expect.any(String)}});
 });
});
