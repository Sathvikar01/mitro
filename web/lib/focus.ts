/** Moves the keyboard and the screen reader to a place in the page. The page does not scroll. */
export function focusOn(element: HTMLElement | null | undefined) {
  if (!element) return;
  if (!element.hasAttribute("tabindex")) element.tabIndex = -1;
  element.focus({ preventScroll: true });
}

/** What stands next to an entry in a list. When the entry is deleted, the focus goes there. */
export function besideOf(id: string): HTMLElement | null {
  const entry = document.getElementById(id);
  return (entry?.nextElementSibling ??
    entry?.previousElementSibling ??
    document.querySelector("h1")) as HTMLElement | null;
}
