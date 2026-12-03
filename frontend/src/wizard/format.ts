/** "free_shipping" -> "Free shipping" */
export function humanize(id: string): string {
  const s = id.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Indian digit grouping, e.g. 412000 -> "4,12,000" */
export function formatCount(n: number): string {
  return n.toLocaleString("en-IN");
}

export const CHANNEL_LABELS: Record<string, string> = {
  push: "Push", email: "Email", sms: "SMS", whatsapp: "WhatsApp",
  in_app: "In-app", web: "Web on-site", retargeting: "Retargeting",
};

export const OUTCOME_LABELS: Record<string, string> = {
  order_placed: "Order placed",
  checkout_restarted: "Checkout restarted",
  cart_reopened: "Cart reopened",
  app_opened: "App opened from nudge",
  cta_clicked: "Nudge CTA clicked",
  message_opened: "Message opened",
  refunded: "Returned / refunded",
  unsubscribed: "Unsubscribed",
  bought_elsewhere: "Bought elsewhere",
  ignored: "Ignored",
};

// Backend uses Python weekday numbers: Monday = 0 ... Sunday = 6.
export const WEEKDAYS = ["M", "T", "W", "T", "F", "S", "S"] as const;
/** Channels a campaign can use, even when the active campaign was saved without them. */
export const SELECTABLE_CHANNELS = ["push", "email", "sms", "whatsapp"] as const;

/** Who may receive each channel. A channel with no rule would be offered to every customer. */
export const CHANNEL_ELIGIBILITY: Record<string, string> = {
  push: "has_app",
  email: "email_opt_in",
  sms: "sms_opt_in",
  whatsapp: "whatsapp_opt_in",
};