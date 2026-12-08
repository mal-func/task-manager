import { fireEvent, render, screen } from "@testing-library/react";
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
  
  it("offers only valid primary parents for unclassified hierarchy nodes", () => {
    const hierarchyGraph: HierarchyGraph = {
      nodes: [
        { id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
        { id: "subject", type: "subject", title: "Memory", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
        { id: "activity", type: "activity", title: "Read paper", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
        { id: "task", type: "task", title: "Annotate", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
      ],
      relationships: [],
      sessions: [],
    };
    const onAssign = vi.fn();
    render(<InboxPage graph={hierarchyGraph} onOpen={vi.fn()} onAssign={onAssign}/>);
    const activitySelect = screen.getByRole("combobox", { name: "Choose a place for Read paper" });
    expect(activitySelect.querySelectorAll("option")).toHaveLength(2);
    expect(activitySelect.querySelector('option[value="area"]')).toBeInTheDocument();
    expect(activitySelect.querySelector('option[value="subject"]')).not.toBeInTheDocument();
    fireEvent.change(activitySelect, { target: { value: "area" } });
    fireEvent.click(screen.getAllByRole("button", { name: /Place item/ })[0]);
    expect(onAssign).toHaveBeenCalledWith(hierarchyGraph.nodes[2], hierarchyGraph.nodes[0]);
    const taskSelect = screen.getByRole("combobox", { name: "Choose a place for Annotate" });
    expect(taskSelect.querySelectorAll("option")).toHaveLength(2);
    expect(taskSelect.querySelector('option[value="activity"]')).toBeInTheDocument();
    expect(taskSelect.querySelector('option[value="area"]')).not.toBeInTheDocument();
  });

  it("keeps non-hierarchy memory objects in Inbox without inventing a primary parent", () => {
    render(<InboxPage graph={graph} onOpen={vi.fn()} onAssign={vi.fn()}/>);
    expect(screen.getByText("This record type is outside the primary hierarchy.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Place item/ })).toBeDisabled();
  });
});
});
