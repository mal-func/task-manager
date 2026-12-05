import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import Breadcrumb from "./Breadcrumb";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Breadcrumb />
    </MemoryRouter>,
  );
}

describe("Breadcrumb", () => {
  it("does not duplicate the Memory workspace label on its landing route", () => {
    const { container } = renderAt("/dashboard");
    expect(container).toBeEmptyDOMElement();
  });

  it("does not render breadcrumbs for removed template routes", () => {
    const { container } = renderAt("/graphs");
    expect(container).toBeEmptyDOMElement();
  });

  it("does not render breadcrumbs for unknown routes", () => {
    const { container } = renderAt("/some-unregistered-path");
    expect(container).toBeEmptyDOMElement();
  });
});
