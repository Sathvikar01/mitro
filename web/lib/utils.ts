import { createCn } from "cn/config";

/** Joins class names, and the last one wins. It has to know our text sizes: without them,
 * "text-small text-soft" looks like two colours, and the size goes away. */
export const cn = createCn({
  extend: {
    classGroups: { "font-size": [{ text: ["small", "lead", "title", "page", "hero"] }] },
  },
});
