import { HandieLogo } from "@/components/brand/handie-logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col px-6 pt-14 pb-10 sm:items-center sm:justify-center sm:pt-10">
      <div className="flex w-full max-w-sm flex-col gap-10">
        <HandieLogo animated className="-ml-1" />
        <div className="animate-rise">{children}</div>
      </div>
    </main>
  );
}
