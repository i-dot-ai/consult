import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/svelte";

import StagesSidebar, { type StagesSidebarItem } from "./StagesSidebar.svelte";

describe("StagesSidebar", () => {
  const TEST_DATA: { title: string; items: StagesSidebarItem[] } = {
    title: "Test Title",
    items: [
      {
        text: "Item 1",
        status: "done",
      },
      {
        text: "Item 2",
        status: "current",
      },
      {
        text: "Item 3",
        status: "future",
      },
    ],
  };

  const notDoneItems = TEST_DATA.items.filter((item) => item.status !== "done");

  const itemsWithUrls = TEST_DATA.items.map((item) => ({
    ...item,
    url: `/test-url/${item.text}`,
  }));
  const doneItemsWithUrls = itemsWithUrls.filter(
    (item) => item.status === "done",
  );

  it.each(TEST_DATA.items)("renders the item title", async (item) => {
    render(StagesSidebar, TEST_DATA);

    expect(screen.getByText(item.text)).toBeInTheDocument();
  });

  it("renders check icons for done items", async () => {
    render(StagesSidebar, TEST_DATA);

    const doneItems = TEST_DATA.items.filter((item) => item.status === "done");
    expect(screen.getAllByTestId("check-icon")).toHaveLength(doneItems.length);
  });

  it.each(notDoneItems)(
    "renders numbers for items that are not done",
    async (item) => {
      render(StagesSidebar, TEST_DATA);

      const itemIndex = TEST_DATA.items.findIndex(
        (currentItem) => item.text === currentItem.text,
      );
      const itemOrder = itemIndex + 1;
      expect(
        screen.getByTestId(`number-display-${itemOrder}`),
      ).toHaveTextContent(itemOrder.toString());
    },
  );

  it.each(doneItemsWithUrls)(
    "renders links for items with url",
    async (item) => {
      render(StagesSidebar, { ...TEST_DATA, items: itemsWithUrls });

      expect(
        screen.getByRole("button", { name: item.text }),
      ).toBeInTheDocument();
    },
  );

  it("matches snapshot", async () => {
    const { container } = render(StagesSidebar, TEST_DATA);
    expect(container).toMatchSnapshot();
  });
});
