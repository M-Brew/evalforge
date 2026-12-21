export function formatDate(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export function formatNumber(
  value: number | null | undefined
): string {
  if (value === null || value === undefined) {
    return "—";
  }

  return new Intl.NumberFormat().format(value);
}

export function formatPercentage(
  value: number | null | undefined
): string {
  if (value === null || value === undefined) {
    return "—";
  }

  return `${value.toFixed(2)}%`;
}

export function formatCurrency(
  value: number | null | undefined
): string {
  if (value === null || value === undefined) {
    return "—";
  }

  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 6,
  }).format(value);
}

export function formatLatency(
  value: number | null | undefined
): string {
  if (value === null || value === undefined) {
    return "—";
  }

  return `${value.toFixed(0)} ms`;
}