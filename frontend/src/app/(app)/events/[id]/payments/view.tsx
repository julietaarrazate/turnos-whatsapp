"use client";

import { EventPaymentsView } from "@/features/payments/event-payments";
import { useSegment } from "@/lib/route-params";

export function View() {
  return <EventPaymentsView id={useSegment(1)} />;
}
