import type * as React from "react";

import { cn } from "@/lib/utils";

/** A styled native select: keyboard and screen-reader behaviour come from the browser. */
function Select({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <select
      data-slot="select"
      className={cn("h-8 rounded-md border border-border bg-background px-2 text-sm", className)}
      {...props}
    />
  );
}

export { Select };
