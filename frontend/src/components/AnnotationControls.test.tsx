import { useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { AnnotationControls } from "./AnnotationControls";
import type { AnnotationLayout } from "../types/visual";

afterEach(cleanup);

function Editor({ disabled = false }) {
  const [layout, setLayout] = useState<AnnotationLayout | null>(null);
  return <><AnnotationControls index={1} value={layout} disabled={disabled} onChange={setLayout} /><output>{JSON.stringify(layout)}</output></>;
}

it("places the selected annotation manually, changes its width, and resets to the template", () => {
  render(<Editor />);
  fireEvent.click(screen.getByRole("checkbox", { name: "Place annotation 2 manually" }));
  fireEvent.change(screen.getByRole("slider", { name: "Annotation 2 horizontal position" }), { target: { value: "63" } });
  fireEvent.change(screen.getByRole("spinbutton", { name: "Annotation 2 text width value" }), { target: { value: "28" } });
  expect(screen.getByRole("status").textContent).toContain('"x":63');
  expect(screen.getByRole("status").textContent).toContain('"width":28');
  fireEvent.click(screen.getByRole("button", { name: "Reset to template position" }));
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(screen.queryByRole("slider")).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("null");
});

it("locks annotation placement on an approved poster", () => {
  render(<Editor disabled />);
  expect(screen.getByRole("checkbox")).toBeDisabled();
});
