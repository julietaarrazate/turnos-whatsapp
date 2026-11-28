import { Suspense } from "react";

import { ChatPage } from "@/features/chat/chat";

export const metadata = { title: "Chat" };

export default function Page() {
  return (
    <Suspense>
      <ChatPage />
    </Suspense>
  );
}
