/** Let a typed apostrophe find a typographic one, preserving marks in Indic scripts. */
export const searchable = (value: string) => value.normalize().toLowerCase().replace(/[’']/g, "");
