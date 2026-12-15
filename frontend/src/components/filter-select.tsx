"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

const ALL = "__all__"; // Radix Select cannot hold an empty string, so "no filter" gets a sentinel

/** A filter dropdown where "" means "no filter" (the first option, labelled `allLabel`). */
export function FilterSelect({
  value,
  onChange,
  allLabel,
  options,
  label,
  className,
  disabled,
}: {
  value: string;
  onChange: (value: string) => void;
  allLabel: string;
  options: { value: string; label?: string }[] | readonly string[];
  label: string;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <Select value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)} disabled={disabled}>
      <SelectTrigger aria-label={label} className={cn("w-52", className)}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{allLabel}</SelectItem>
        {options.map((o) => {
          const v = typeof o === "string" ? o : o.value;
          const l = typeof o === "string" ? o : (o.label ?? o.value);
          return (
            <SelectItem key={v} value={v}>
              {l}
            </SelectItem>
          );
        })}
      </SelectContent>
    </Select>
  );
}
