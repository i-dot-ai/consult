import { describe, expect, it } from "vitest";
import {
  render,
  screen,
} from "@testing-library/svelte";

import StepHeader, { type Props } from "./StepHeader.svelte";

const TEST_DATA: Props = {
    backUrl: "/test/url",
    backText: "Go Back",
    title: "Test Title",
    isExternal: true,
};

describe("StepHeader", () => {
  it("renders props", async () => {
    render(StepHeader, TEST_DATA);

    expect(
      screen.getByText(TEST_DATA.title),
    ).toBeInTheDocument();

    const backLink = screen.getByRole("button", { name: TEST_DATA.backText });
    expect(backLink).toBeInTheDocument();
    expect(backLink).toHaveAttribute("href", TEST_DATA.backUrl);
    expect(screen.getByTestId("external-tag")).toBeInTheDocument();
  });

  it("does not render external tag if set to false", async () => {
    render(StepHeader, { ...TEST_DATA, isExternal: false });

    expect(screen.queryByTestId("external-tag")).not.toBeInTheDocument();
  });

  it("matches snapshot", async () => {
    const { container } = render(StepHeader, TEST_DATA);

    expect(container).toMatchSnapshot();
  });
});
