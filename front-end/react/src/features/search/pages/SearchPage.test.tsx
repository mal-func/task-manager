import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SearchPage from "./SearchPage";
import type { HierarchyGraph } from "@/features/hierarchy/types";

const graph: HierarchyGraph = {
  nodes: [{ id: "area", type: "life_area", title: "Research", description: null, properties: {}, status: null, createdAt: "", updatedAt: "" }],
  relationships: [],
  sessions: [],
};

describe("SearchPage", () => {
  it("returns matching records with their hierarchy context", () => {
    const onQueryChange = vi.fn();
    render(<SearchPage graph={graph} query="research" onQueryChange={onQueryChange} onOpen={vi.fn()}/>);
    expect(screen.getByText("1 result")).toBeInTheDocument();
    expect(screen.getByText(/life area/i)).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: /search your memory/i }), { target: { value: "different" } });
    expect(onQueryChange).toHaveBeenCalledWith("different");
  });
});
