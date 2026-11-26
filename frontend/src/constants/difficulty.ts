// Never shown before answering (docs/ui-ux-specification.md) — only in the
// post-submit feedback panel, per product decision.
export const DIFFICULTY_LABELS: Record<string, string> = {
  A1: "A1 · Débutant",
  A2: "A2 · Élémentaire",
  B1: "B1 · Facile",
  B2: "B2 · Normal",
  C1: "C1 · Difficile",
  C2: "C2 · Expert",
};

export const DIFFICULTY_PILL: Record<string, string> = {
  A1: "pill-level-a1",
  A2: "pill-level-a2",
  B1: "pill-level-b1",
  B2: "pill-level-b2",
  C1: "pill-level-c1",
  C2: "pill-level-c2",
};

export const DIFFICULTY_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
