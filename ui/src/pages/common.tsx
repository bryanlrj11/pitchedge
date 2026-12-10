import { Badge } from "@/components/ui/badge";

export function Status({ status }: { status: string }) {
  return <Badge variant="muted">{status}</Badge>;
}

export function Loading({ what }: { what: string }) {
  return <p className="text-sm text-muted-foreground">Loading {what}…</p>;
}

export function Failed({ what, error }: { what: string; error: unknown }) {
  return (
    <p className="text-sm text-bad">
      Could not load {what}: {String(error)}
    </p>
  );
}
