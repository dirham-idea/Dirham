import { useId } from "react";
import { Link } from "@tanstack/react-router";
import { useQueries, useQuery } from "@tanstack/react-query";
import { BooksIcon, CheckCircleIcon, ScalesIcon, CircleDashedIcon } from "@phosphor-icons/react";
import { api } from "@/actions/api";
import { usePolicies } from "@/actions/hooks/use-policies";
import { PolicyStatus } from "@/actions/policies";
import { currentUserQueryOptions } from "@/routes/(app)/route";

// What every compliance check compares a contract against: the user's active
// policies and the Algerian law loaded into the graph. A domain with no
// articles is shown as not loaded yet; a down graph is said, not hidden.

interface LawDomain {
  slug: string;
  name: string;
  is_base: boolean;
}

interface DomainArticles {
  total: number;
  articles: { law_id: string }[];
}

export function CheckBasis() {
  const uid = useId();
  const { data: user } = useQuery(currentUserQueryOptions);
  const { data: policies, isLoading: policiesLoading } = usePolicies(
    { created_by: user?.email, status: PolicyStatus.ACTIVE },
    { enabled: !!user?.email },
  );
  const domains = useQuery({
    queryKey: ["law", "domains"],
    queryFn: () => api.get<{ domains: LawDomain[] }>("/law/domains"),
    staleTime: 5 * 60_000,
  });
  const counts = useQueries({
    queries: (domains.data?.domains ?? []).map((d) => ({
      queryKey: ["law", "articles", d.slug, "summary"],
      // 200 is the endpoint's cap: enough to name the laws of a domain.
      queryFn: () => api.get<DomainArticles>(`/law/articles?domain=${d.slug}&limit=200`),
      staleTime: 5 * 60_000,
      retry: 1,
    })),
  });

  const active = policies?.length ?? 0;
  const graphDown = domains.isError || counts.some((c) => c.isError);

  return (
    <section aria-labelledby={`${uid}-title`} className="rounded-xl border bg-card px-6 py-5 shadow-island">
      <h2 id={`${uid}-title`} className="text-base font-semibold font-title">
        What each check compares against
      </h2>

      <Link
        to="/policies"
        className="group mt-4 flex items-center gap-3 rounded-lg border px-4 py-3 transition-colors hover:bg-muted/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-700"
      >
        <BooksIcon aria-hidden className="size-5 shrink-0 text-zinc-600" />
        <span className="flex-1 text-sm">
          {policiesLoading ? (
            "Your policies"
          ) : active === 0 ? (
            <>
              <span className="font-medium">No active policy yet.</span>{" "}
              <span className="text-zinc-600">Add one so checks follow your own rules.</span>
            </>
          ) : (
            <>
              <span className="font-semibold tabular-nums">{active}</span> active{" "}
              {active === 1 ? "policy" : "policies"} <span className="text-zinc-600">in your library</span>
            </>
          )}
        </span>
        <span className="text-sm font-medium text-orange-700 group-hover:underline">Manage</span>
      </Link>

      <div className="mt-4 flex items-center gap-2 text-sm font-medium">
        <ScalesIcon aria-hidden className="size-5 text-zinc-600" />
        Algerian law
      </div>

      {graphDown ? (
        <p role="status" className="mt-2 text-sm text-red-700">
          The law library can't be reached right now, so checks that need it will fail until it is back.
        </p>
      ) : (
        <ul className="mt-2 divide-y">
          {(domains.data?.domains ?? []).map((d, i) => {
            const q = counts[i];
            const total = q?.data?.total ?? 0;
            const laws = new Set(q?.data?.articles.map((a) => a.law_id) ?? []);
            const loaded = total > 0;
            return (
              <li key={d.slug} className="flex items-center gap-3 py-2.5 text-sm">
                {loaded ? (
                  <CheckCircleIcon aria-hidden weight="fill" className="size-4 shrink-0 text-green-700" />
                ) : (
                  <CircleDashedIcon aria-hidden className="size-4 shrink-0 text-zinc-500" />
                )}
                <span className="flex-1">{d.name}</span>
                <span className="text-zinc-600 tabular-nums">
                  {q?.isLoading
                    ? "…"
                    : loaded
                      ? `${total} ${total === 1 ? "article" : "articles"}, ${laws.size} ${laws.size === 1 ? "law" : "laws"}`
                      : "Not loaded yet"}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
