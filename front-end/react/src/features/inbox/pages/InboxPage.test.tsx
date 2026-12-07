import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import InboxPage from "./InboxPage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [{ id: "idea", type: "idea", title: "Unsorted thought", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" }],
  relationships: [],
  sessions: [],
};

describe("InboxPage", () => {
  it("shows unclassified items and offers a hierarchy destination", () => {
    render(<InboxPage graph={graph} onOpen={vi.fn()} onAssign={vi.fn()}/>);
    expect(screen.getByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.getByText("Unsorted thought")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /choose a place/i })).toBeInTheDocument();
  });
});
