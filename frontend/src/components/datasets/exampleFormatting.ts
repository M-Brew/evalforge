import { DatasetExample } from "@/lib/types";

/**
 * Input keys shown first, in this order, when present. Other keys
 * follow alphabetically, and long supporting text (context-like
 * keys) goes last. PostgreSQL's JSONB storage does not keep the
 * key order of the uploaded file, so the API's order is not
 * meaningful.
 */
const LEADING_INPUT_KEYS = [
  "question",
  "query",
  "prompt",
  "instruction",
  "input",
  "text",
  "message",
];

const TRAILING_INPUT_KEYS = [
  "context",
  "contexts",
  "documents",
  "passages",
  "history",
];

function inputKeyRank(key: string): [number, number, string] {
  const leading = LEADING_INPUT_KEYS.indexOf(key);
  if (leading !== -1) return [0, leading, key];

  const trailing = TRAILING_INPUT_KEYS.indexOf(key);
  if (trailing !== -1) return [2, trailing, key];

  return [1, 0, key];
}

export function sortInputKeys(keys: Iterable<string>): string[] {
  return [...new Set(keys)].sort((a, b) => {
    const [groupA, orderA, nameA] = inputKeyRank(a);
    const [groupB, orderB, nameB] = inputKeyRank(b);

    return (
      groupA - groupB ||
      orderA - orderB ||
      nameA.localeCompare(nameB)
    );
  });
}

/** Every input key used by any of the examples, display-ordered. */
export function collectInputKeys(
  examples: DatasetExample[]
): string[] {
  return sortInputKeys(
    examples.flatMap((example) => Object.keys(example.input ?? {}))
  );
}

/** "reference_context" -> "Reference context", "userId" -> "User id". */
export function humanizeKey(key: string): string {
  const words = key
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_\-.]+/g, " ")
    .trim()
    .toLowerCase();

  return words
    ? words[0].toUpperCase() + words.slice(1)
    : key;
}

/** Whether a value has nothing to show. */
export function isEmptyValue(value: unknown): boolean {
  return (
    value === null ||
    value === undefined ||
    (typeof value === "string" && value.trim() === "")
  );
}

/**
 * One-line text for a table cell: strings as they are,
 * other values as compact JSON.
 */
export function formatCellValue(value: unknown): string {
  if (isEmptyValue(value)) return "";
  if (typeof value === "string") return value;

  return JSON.stringify(value);
}

/**
 * Text for the detail view: strings as they are, other values
 * as indented JSON.
 */
export function formatDetailValue(value: unknown): string {
  if (isEmptyValue(value)) return "";
  if (typeof value === "string") return value;

  return JSON.stringify(value, null, 2);
}
