"use client";

import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/** Icon-only button with a tooltip. Extra props are forwarded, so it can sit inside a dialog trigger. */
export function IconAction({
  label,
  destructive = false,
  className,
  children,
  ...props
}: { label: string; destructive?: boolean } & Omit<ComponentProps<typeof Button>, "variant" | "size" | "aria-label">) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={label}
          className={cn(
            "text-muted-foreground",
            destructive ? "hover:bg-destructive/10 hover:text-destructive" : "hover:bg-brand/10 hover:text-brand",
            className,
          )}
          {...props}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}
