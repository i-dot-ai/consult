import Star from "../../svg/material/Star.svelte";
import ButtonTest from "./ButtonTest.svelte";
import { createRawSnippet } from "svelte";

const variant = $state("default");
const highlighted = $state(false);
const highlightVariant = $state("dark");
const disabled = $state(false);

const children = createRawSnippet(() => ({
  render: () => "<p>Button Text</p>",
}));
const handleClick = () => console.log("handleClick is called");

const icon = Star;

export default {
  name: "Button",
  component: ButtonTest,
  category: "Inputs",
  props: [
    {
      name: "variant",
      value: variant,
      type: "select",
      options: [
        { value: "default", label: "default" },
        { value: "gray", label: "gray" },
        { value: "primary", label: "primary" },
        { value: "ghost", label: "ghost" },
        { value: "approve", label: "approve" },
        { value: "outline", label: "outline" },
        { value: "warning", label: "warning" },
        { value: "danger", label: "danger" },
        { value: "dot", label: "dot" },
        { value: "text", label: "text" },
      ],
    },
    { name: "highlighted", value: highlighted, type: "bool" },
    {
      name: "highlightVariant",
      value: highlightVariant,
      type: "select",
      options: [
        { value: "dark", label: "dark" },
        { value: "light", label: "light" },
        { value: "primary", label: "primary" },
        { value: "approve", label: "approve" },
        { value: "none", label: "none" },
      ],
    },
    { name: "disabled", value: disabled, type: "bool" },
    { name: "handleClick", value: handleClick, type: "func" },
    { name: "children", value: children, type: "func" },
    { name: "Icon", value: undefined, type: "func" },
  ],
  stories: [
    {
      name: "Primary with Icon",
      props: {
        variant: "primary",
        Icon: icon,
        children: children,
      },
    },
    {
      name: "Approve with Icon",
      props: {
        variant: "approve",
        Icon: icon,
        children: children,
      },
    },
    {
      name: "Default with Highlight",
      props: {
        variant: "default",
        highlighted: true,
        Icon: icon,
        children: children,
      },
    },
  ],
};
