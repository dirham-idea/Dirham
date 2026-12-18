import { EnvelopeSimpleIcon, GlobeIcon, MapPinIcon, PhoneIcon, SealCheckIcon } from "@phosphor-icons/react";
import { useQuery } from "@tanstack/react-query";
import { LANGUAGE_LABELS, lawyerActions, type LawDomainOption, type Lawyer } from "@/actions/lawyers";
import { cn } from "@/lib/utils";

/** One lawyer's listing, as they wrote it. Bar membership is "self-declared"
 * until a Derham operator has checked it (FR-LAW-19). */
export function LawyerCard({
  lawyer,
  domains,
  compact = false,
}: {
  lawyer: Lawyer;
  domains?: LawDomainOption[];
  compact?: boolean;
}) {
  // The chat shows cards without the page's domain list; fetch it (cached).
  const { data } = useQuery({ queryKey: ["lawyers", "domains"], queryFn: lawyerActions.domains, staleTime: Infinity, enabled: !domains });
  const known = domains ?? data?.domains;
  const domainName = (slug: string) => known?.find((d) => d.slug === slug)?.name_fr ?? slug;
  return (
    <div className={cn("rounded-xl border bg-card", compact ? "p-3 space-y-1.5" : "p-4 space-y-2 shadow-island")}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className={cn("font-semibold text-foreground", compact ? "text-sm" : "text-base")}>{lawyer.full_name}</p>
          <p className="text-xs text-muted-foreground">
            {lawyer.bar}
            {lawyer.bar_number ? ` · n° ${lawyer.bar_number}` : ""}
          </p>
        </div>
        {lawyer.bar_verified ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
            <SealCheckIcon className="size-3.5" aria-hidden />
            Bar membership checked
          </span>
        ) : (
          <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
            Self-declared
          </span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="inline-flex items-center gap-1 text-xs text-foreground/80">
          <MapPinIcon className="size-3.5 text-orange-700" aria-hidden />
          {lawyer.wilaya}
        </span>
        {lawyer.domains.map((d) => (
          <span key={d} className="rounded-full bg-orange-500/10 px-2 py-0.5 text-[11px] font-medium text-orange-800">
            {domainName(d)}
          </span>
        ))}
        {lawyer.languages.map((l) => (
          <span key={l} className="rounded-full border px-2 py-0.5 text-[11px] text-muted-foreground">
            {LANGUAGE_LABELS[l] ?? l}
          </span>
        ))}
      </div>
      {lawyer.bio && !compact && (
        <p className="text-sm text-muted-foreground" dir="auto">
          {lawyer.bio}
        </p>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {lawyer.email && (
          <a href={`mailto:${lawyer.email}`} className="inline-flex items-center gap-1 text-primary hover:underline">
            <EnvelopeSimpleIcon className="size-3.5" aria-hidden />
            {lawyer.email}
          </a>
        )}
        {lawyer.phone && (
          <a href={`tel:${lawyer.phone.replace(/\s+/g, "")}`} className="inline-flex items-center gap-1 text-primary hover:underline">
            <PhoneIcon className="size-3.5" aria-hidden />
            {lawyer.phone}
          </a>
        )}
        {lawyer.website && (
          <a href={lawyer.website} target="_blank" rel="noreferrer nofollow" className="inline-flex items-center gap-1 text-primary hover:underline">
            <GlobeIcon className="size-3.5" aria-hidden />
            Website
          </a>
        )}
      </div>
    </div>
  );
}
