const formatter = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" });

/** Formats an amount in minor units, such as cents. */
export function formatMoney(minor: number): string {
  return formatter.format(minor / 100);
}
