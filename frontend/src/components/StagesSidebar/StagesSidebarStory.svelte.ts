import OpenInNew from "../svg/material/OpenInNew.svelte";
import StagesSidebar, { type StagesSidebarItem } from "./StagesSidebar.svelte";

let title = $state("Stages of this consultation");
let items: StagesSidebarItem[] = $state([
    {
        text: "Data set-up",
        status: "done",
        Icon: OpenInNew,
    },
    {
        text: "Finding themes",
        status: "done",
        Icon: OpenInNew,
    },
    {
        text: "Finalising themes",
        status: "current",
    },
    {
        text: "Assigning themes",
        status: "future",
    },
    {
        text: "Analysis",
        status: "future",
    },
]);

export default {
  name: "StagesSidebar",
  component: StagesSidebar,
  props: [
    { name: "title", value: title, type: "text" },
    { name: "items", value: items, type: "json" },
  ],
  stories: [
    {
        name: "With Urls",
        props: {
            items: items.map(item => ({
                ...item,
                url: "/some/url"
            })),
        },
    },
  ],
};
