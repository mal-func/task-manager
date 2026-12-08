import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import InboxPage from "./InboxPage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [{ id: "idea", type: "idea", title: "Unsorted thought", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" }],
  relationships: [],
  sessions: [],
};

describe("InboxPage", () => {
  it("shows unclassified items and keeps unsupported primary placement disabled", () => {
    render(<InboxPage graph={graph} onOpen={vi.fn()} onAssign={vi.fn()}/>);
    expect(screen.getByRole("heading", { name: "Inbox" })).toBeInTheDocument();
    expect(screen.getByText("Unsorted thought")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: /choose a place/i })).toBeInTheDocument();
    expect(screen.getByText("This record type is outside the primary hierarchy.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Place item/ })).toBeDisabled();
  });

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
    fireEvent.click(within(activitySelect.closest("article") as HTMLElement).getByRole("button", { name: /Place item/ }));
    expect(onAssign).toHaveBeenCalledWith(hierarchyGraph.nodes[2], hierarchyGraph.nodes[0]);
    const taskSelect = screen.getByRole("combobox", { name: "Choose a place for Annotate" });
    expect(taskSelect.querySelectorAll("option")).toHaveLength(2);
    expect(taskSelect.querySelector('option[value="activity"]')).toBeInTheDocument();
    expect(taskSelect.querySelector('option[value="area"]')).not.toBeInTheDocument();
  });

  it("shows the clear Inbox empty state", () => {
    render(<InboxPage graph={{ nodes: [], relationships: [], sessions: [] }} onOpen={vi.fn()} onAssign={vi.fn()}/>);
    expect(screen.getByRole("heading", { name: "Your inbox is clear" })).toBeInTheDocument();
    expect(screen.getByText("New unclassified captures will appear here.")).toBeInTheDocument();
  });
});
