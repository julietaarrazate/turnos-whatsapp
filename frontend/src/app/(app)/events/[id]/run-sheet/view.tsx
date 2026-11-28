"use client";

import { EventRunSheet } from "@/features/events/event-run-sheet";
import { useSegment } from "@/lib/route-params";

export function View() {
  return <EventRunSheet id={useSegment(1)} />;
}
