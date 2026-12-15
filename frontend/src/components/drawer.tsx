"use client";

import type { ReactNode } from "react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

/** Slide-over panel (shadcn Sheet on Radix Dialog: focus trap, Escape, outside click, scroll lock).
 * Children are mounted only while it is open, so a form inside starts empty each time. */
export function Drawer({
  open,
  onClose,
  title,
  description,
  size = "md",
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  size?: "md" | "lg";
  children: ReactNode;
}) {
  return (
    <Sheet open={open} onOpenChange={(next) => !next && onClose()}>
      <SheetContent
        side="right"
        className={cn("gap-0 p-0", size === "lg" ? "data-[side=right]:sm:max-w-2xl" : "data-[side=right]:sm:max-w-md")}
      >
        <SheetHeader className="border-b px-5 py-4 pr-14">
          <SheetTitle className="text-lg">{title}</SheetTitle>
          <SheetDescription className={description ? undefined : "sr-only"}>{description ?? title}</SheetDescription>
        </SheetHeader>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </SheetContent>
    </Sheet>
  );
}
