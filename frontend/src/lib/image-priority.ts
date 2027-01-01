/** `fetchPriority` in camel case is known to React only from version 19; React 18 warns about it and wants lowercase. */
export const fetchPriority = (level: "high" | "low") => ({ fetchpriority: level });
