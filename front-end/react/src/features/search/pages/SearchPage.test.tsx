import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SearchPage from "./SearchPage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [
    { id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
    { id: "subject", type: "subject", title: "Memory", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
    { id: "activity", type: "activity", title: "Read a paper", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" },
  ],
  relationships: [
    { id: "r1", sourceId: "subject", targetId: "area", type: "part of" },
    { id: "r2", sourceId: "activity", targetId: "area", type: "part of" },
  ],
  sessions: [],
};

describe("SearchPage", () => {
  it("returns matching records with their precise label and hierarchy breadcrumb", () => {
    const onQueryChange = vi.fn();
    render(<SearchPage graph={graph} query="read" onQueryChange={onQueryChange} onOpen={vi.fn()}/>);
    expect(screen.getByText("1 result")).toBeInTheDocument();
    const result = screen.getByRole("button", { name: /Read a paper/ });
    expect(within(result).getByText("activity", { exact: true })).toBeInTheDocument();
    expect(within(result).getByText("Research / Read a paper")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: /search your memory/i }), { target: { value: "different" } });
    expect(onQueryChange).toHaveBeenCalledWith("different");
  });

  it("renders explicit empty-query and no-match states", () => {
    const { rerender } = render(<SearchPage graph={graph} query="" onQueryChange={vi.fn()} onOpen={vi.fn()}/>);
    expect(screen.getByText("Search is across your whole memory graph. Open a life area to narrow the search to its contents.")).toBeInTheDocument();
    rerender(<SearchPage graph={graph} query="nothing-matches" onQueryChange={vi.fn()} onOpen={vi.fn()}/>);
    expect(screen.getByText("No matching items. Try a broader term.")).toBeInTheDocument();
  });
});
