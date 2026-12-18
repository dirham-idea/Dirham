import { useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseIcon, ChatsCircleIcon, CircleNotchIcon, MagnifyingGlassIcon, PencilSimpleIcon, PlusIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { extractErrorMessage } from "@/actions/api";
import { LANGUAGE_LABELS, WILAYAS, lawyerActions, type LawyerFilters } from "@/actions/lawyers";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LawyerCard } from "@/components/lawyers/lawyer-card";
import { LawyerFormDialog } from "@/components/lawyers/lawyer-form-dialog";

export const Route = createFileRoute("/(app)/lawyers")({
  component: RouteComponent,
});

const ANY = "__any";

function RouteComponent() {
  useHeader("Lawyers");
  const [filters, setFilters] = useState<LawyerFilters>({});
  const [search, setSearch] = useState("");
  const [formOpen, setFormOpen] = useState(false);

  const options = useQuery({ queryKey: ["lawyers", "domains"], queryFn: lawyerActions.domains, staleTime: Infinity });
  const mine = useQuery({ queryKey: ["lawyers", "me"], queryFn: lawyerActions.mine });
  const list = useQuery({
    queryKey: ["lawyers", "list", filters],
    queryFn: () => lawyerActions.list(filters),
  });
  const setFilter = (key: keyof LawyerFilters, value: string) =>
    setFilters((f) => ({ ...f, [key]: value === ANY || !value ? undefined : value }));
  const domains = options.data?.domains ?? [];
  const filtered = Object.values(filters).some(Boolean);

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <p className="max-w-2xl text-sm text-zinc-600">
          Lawyers practising Algerian law, listed by themselves. Find one by area of law and wilaya, or{" "}
          <Link to="/law-assistant" className="font-medium text-primary hover:underline">
            ask the law
          </Link>{" "}
          first: it suggests lawyers listed for your question.
        </p>
        <Button className="text-zinc-950" onClick={() => setFormOpen(true)} disabled={mine.isLoading}>
          {mine.data ? <PencilSimpleIcon className="size-4" /> : <PlusIcon className="size-4" />}
          {mine.data ? "Edit my listing" : "I am a lawyer: list me"}
        </Button>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border bg-card p-3 shadow-island">
        <form
          className="relative min-w-56 flex-1"
          onSubmit={(e) => {
            e.preventDefault();
            setFilter("q", search.trim());
          }}
        >
          <MagnifyingGlassIcon className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onBlur={() => setFilter("q", search.trim())}
            placeholder="Name, bar or practice"
            className="pl-9"
            aria-label="Search lawyers"
          />
        </form>
        <Select value={filters.domain ?? ANY} onValueChange={(v) => setFilter("domain", v)}>
          <SelectTrigger className="w-56" aria-label="Area of law">
            <SelectValue placeholder="Any area of law" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ANY}>Any area of law</SelectItem>
            {domains.map((d) => (
              <SelectItem key={d.slug} value={d.slug}>
                {d.name_fr ?? d.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filters.wilaya ?? ANY} onValueChange={(v) => setFilter("wilaya", v)}>
          <SelectTrigger className="w-44" aria-label="Wilaya">
            <SelectValue placeholder="Any wilaya" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ANY}>Any wilaya</SelectItem>
            {WILAYAS.map((w) => (
              <SelectItem key={w} value={w}>
                {w}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={filters.language ?? ANY} onValueChange={(v) => setFilter("language", v)}>
          <SelectTrigger className="w-40" aria-label="Language">
            <SelectValue placeholder="Any language" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ANY}>Any language</SelectItem>
            {(options.data?.languages ?? []).map((l) => (
              <SelectItem key={l} value={l}>
                {LANGUAGE_LABELS[l] ?? l}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setFilters({});
              setSearch("");
            }}
          >
            Clear
          </Button>
        )}
      </div>

      {list.isLoading && (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
          <CircleNotchIcon className="size-5 animate-spin" aria-hidden />
          Loading the directory…
        </div>
      )}
      {list.error && (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-destructive">
          <WarningCircleIcon className="size-5" aria-hidden />
          {extractErrorMessage(list.error)}
        </div>
      )}
      {list.data && list.data.lawyers.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed bg-card/60 px-6 py-14 text-center">
          <BriefcaseIcon className="size-8 text-orange-700" aria-hidden />
          <p className="font-medium">{filtered ? "No lawyer matches these filters yet" : "No lawyer is listed yet"}</p>
          <p className="max-w-md text-sm text-muted-foreground">
            The directory only shows lawyers who listed themselves; nothing here is made up. If you are a lawyer, list
            yourself so people with a question in your area can find you.
          </p>
          <div className="flex flex-wrap justify-center gap-2">
            <Button className="text-zinc-950" onClick={() => setFormOpen(true)}>
              <PlusIcon className="size-4" />
              List me
            </Button>
            <Button variant="outline" asChild>
              <Link to="/law-assistant">
                <ChatsCircleIcon className="size-4" />
                Ask the law
              </Link>
            </Button>
          </div>
        </div>
      )}
      {list.data && list.data.lawyers.length > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground">
            {list.data.total} {list.data.total === 1 ? "lawyer" : "lawyers"}; those whose bar membership Derham checked come first.
          </p>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {list.data.lawyers.map((l) => (
              <LawyerCard key={l.id} lawyer={l} domains={domains} />
            ))}
          </div>
        </>
      )}

      <LawyerFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        current={mine.data ?? null}
        domains={domains}
        languages={options.data?.languages ?? []}
      />
    </>
  );
}
