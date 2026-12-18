import { useId } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { formatDistanceToNowStrict } from "date-fns";
import { activityActions, type ActivityEntry } from "@/actions/activity";
import { organizationsActions } from "@/actions/organizations";
import { currentUserQueryOptions } from "@/routes/(app)/route";
import { getStatusLabel } from "@/lib/contract-status";
import type { ContractDocument, ContractStatus } from "@/actions/contracts";

// The organisation's audit log, read as a timeline. Sign-ins are left out:
// they say nothing about contracts. If the log isn't readable for this user
// the panel isn't shown at all, rather than shown empty.

const SHOWN = 6;

function phrase(e: ActivityEntry): string | null {
  const status = e.metadata.new_status as ContractStatus | undefined;
  switch (e.action_type) {
    case "contract.created":
      return "added";
    case "contract.updated":
      return "edited";
    case "contract.clause_updated":
      return "edited a clause of";
    case "contract.status_changed":
      return status ? `marked ${getStatusLabel(status).toLowerCase()}` : "changed the status of";
    case "contract.approved":
      return "approved";
    case "contract.signed":
      return "signed";
    case "contract.deleted":
      return "deleted";
    case "contract.extraction_done":
      return "finished reading the clauses of";
    case "contract.compliance_done":
      return "finished the compliance check of";
    case "contract.extraction_failed":
      return "couldn't read the clauses of";
    case "contract.compliance_failed":
      return "couldn't finish the compliance check of";
    case "comment.created":
      return "commented on";
    case "approval.assigned":
      return "asked for a sign-off on";
    case "approval.decided":
      return "recorded a sign-off on";
    case "policy.created":
      return "created the policy";
    case "policy.updated":
      return "updated the policy";
    case "policy.deleted":
      return "deleted the policy";
    case "member.invited":
      return "invited a team member";
    case "member.removed":
      return "removed a team member";
    case "member.role_changed":
      return "changed a team member's role";
    default:
      return null;
  }
}

// The API stores UTC without a zone designator.
const parseUtc = (s: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`);

export function RecentActivity({ contracts }: { contracts: ContractDocument[] }) {
  const uid = useId();
  const { data: me } = useQuery(currentUserQueryOptions);
  const feed = useQuery({
    queryKey: ["activity", "dashboard"],
    queryFn: () => activityActions.getFeed(0, 40),
    retry: false,
  });
  const members = useQuery({
    queryKey: ["organizations", "members"],
    queryFn: () => organizationsActions.getMembers(),
    retry: false,
    staleTime: 5 * 60_000,
  });

  if (feed.isError) return null;

  const byId = new Map(contracts.map((c) => [c._id, c]));
  const nameOf = (id: string) => {
    if (id === "system") return "Derham";
    if (id === me?.id) return "You";
    const m = members.data?.find((x) => x.user_id === id);
    return m?.full_name || m?.email || "A team member";
  };
  const entries = (feed.data?.items ?? [])
    .map((e) => ({ e, verb: phrase(e) }))
    .filter((x): x is { e: ActivityEntry; verb: string } => x.verb !== null)
    .slice(0, SHOWN);

  return (
    <section aria-labelledby={`${uid}-title`} className="rounded-xl border bg-card px-6 py-5 shadow-island">
      <h2 id={`${uid}-title`} className="text-base font-semibold font-title">
        Recent activity
      </h2>
      {feed.isLoading ? (
        <p className="mt-3 text-sm text-zinc-600">Loading</p>
      ) : entries.length === 0 ? (
        <p className="mt-3 text-sm text-zinc-600">Uploads, checks, edits and sign-offs will show here.</p>
      ) : (
        <ol className="relative mt-4 space-y-4 border-s ps-5">
          {entries.map(({ e, verb }) => {
            const contract = e.target_type === "contract" ? byId.get(e.target_id) : undefined;
            const label =
              contract?.file_name ??
              (typeof e.metadata.file_name === "string" ? e.metadata.file_name : undefined) ??
              (typeof e.metadata.name === "string" ? e.metadata.name : undefined);
            const at = parseUtc(e.created_at);
            return (
              <li key={e.id} className="relative text-sm">
                <span
                  aria-hidden
                  className={`absolute -start-[25px] top-1.5 size-2 rounded-full ring-4 ring-card ${
                    e.actor_id === "system" ? "bg-primary" : "bg-zinc-400"
                  }`}
                />
                <p className="text-pretty">
                  <span className="font-medium">{nameOf(e.actor_id)}</span> {verb}
                  {label && (
                    <>
                      {" "}
                      {contract ? (
                        <Link
                          to="/contracts/$id"
                          params={{ id: contract._id }}
                          dir="auto"
                          className="font-medium underline decoration-zinc-300 underline-offset-2 hover:decoration-foreground focus-visible:outline-2 focus-visible:outline-orange-700 rounded-sm"
                        >
                          {label}
                        </Link>
                      ) : (
                        <span dir="auto" className="font-medium">
                          {label}
                        </span>
                      )}
                    </>
                  )}
                </p>
                <time dateTime={at.toISOString()} className="text-xs text-zinc-600">
                  {formatDistanceToNowStrict(at, { addSuffix: true })}
                </time>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
