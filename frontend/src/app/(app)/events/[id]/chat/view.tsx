"use client";

import { ChatThread } from "@/features/chat/chat";
import { useSegment } from "@/lib/route-params";

export function View() {
  return <ChatThread eventId={useSegment(1)} className="h-[calc(100dvh-20rem)] min-h-[24rem]" />;
}
