import { beforeEach,describe,expect,it,vi } from "vitest";
vi.mock("@/api/client/apiClient",()=>({apiClient:{get:vi.fn(),post:vi.fn(),patch:vi.fn(),delete:vi.fn()}}));
import { apiClient } from "@/api/client/apiClient";
import { planningApi } from "./planningApi";
beforeEach(()=>vi.clearAllMocks());
describe("planning API contract",()=>{
 it("sends the required Idempotency-Key header when creating schedules",async()=>{
  vi.mocked(apiClient.post).mockResolvedValueOnce({schedule:{id:"s"}});
  await planningApi.create({nodeId:"00000000-0000-0000-0000-000000000001",scheduleKind:"time_block",plannedStartAt:"2026-12-08T09:00:00Z",plannedEndAt:"2026-12-08T10:00:00Z",deadlineAt:null,targetDurationSeconds:null,timezone:"Asia/Kolkata"});
  expect(apiClient.post).toHaveBeenCalledWith("/planning/schedules",expect.objectContaining({nodeId:"00000000-0000-0000-0000-000000000001"}),{headers:{"Idempotency-Key":expect.any(String)}});
 });

 it("supports user-level availability windows without a node target", async () => {
  vi.mocked(apiClient.post).mockResolvedValueOnce({schedule:{id:"availability"}});
  await planningApi.create({
   nodeId:null,
   scheduleKind:"availability",
   plannedStartAt:"2026-12-08T09:00:00Z",
   plannedEndAt:"2026-12-08T12:00:00Z",
   plannedStartDate:null,
   plannedEndDate:null,
   deadlineAt:null,
   targetDurationSeconds:null,
   timezone:"Asia/Kolkata",
  });
  expect(apiClient.post).toHaveBeenCalledWith("/planning/schedules",expect.objectContaining({
   nodeId:null,
   scheduleKind:"availability",
  }),{headers:{"Idempotency-Key":expect.any(String)}});
 });
});
