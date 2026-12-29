import { Passage } from "@/lib/types";

/** reference_doc_ids as {id: grade}: a plain list grades each 1. */
export function relevanceGrades(
  ids: string[] | Record<string, number> | null | undefined
): Record<string, number> | null {
  if (ids === null || ids === undefined) {
    return null;
  }

  if (Array.isArray(ids)) {
    return Object.fromEntries(ids.map((id) => [id, 1]));
  }

  return Object.fromEntries(
    Object.entries(ids).filter(([, grade]) => grade > 0)
  );
}

/** Relevant ids the passages do not include, in label order. */
export function missedIds(
  passages: Passage[],
  relevance: Record<string, number> | null
): string[] {
  if (!relevance) {
    return [];
  }

  const found = new Set(passages.map((passage) => passage.id));

  return Object.keys(relevance).filter((id) => !found.has(id));
}
