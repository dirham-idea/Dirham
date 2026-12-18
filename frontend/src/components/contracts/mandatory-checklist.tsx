import { CheckCircleIcon, CircleIcon, ScalesIcon, WarningCircleIcon } from "@phosphor-icons/react";
import type { MandatoryChecklist } from "@/actions/contracts";
import { articleLabel } from "@/actions/drafting";

// FR-LAW-07 (#10): what the law requires this kind of contract to say, as the
// last check found it. Each line names the article; a click jumps to the clause.
export function MandatoryChecklistCard({ checklist }: { checklist: MandatoryChecklist }) {
  const STATUS = {
    present: { icon: CheckCircleIcon, cls: "text-green-700", text: "Présente" },
    vague: { icon: WarningCircleIcon, cls: "text-orange-600", text: "Trop vague" },
    missing: { icon: CircleIcon, cls: "text-red-700", text: "Absente" },
  } as const;
  return (
    <div className="p-5 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold flex items-center gap-2 text-foreground/80">
          <ScalesIcon className="size-4 text-muted-foreground" />
          Mentions obligatoires · {checklist.title}
        </h3>
        <span
          className={`text-xs font-medium px-2 py-1 rounded-full ${
            checklist.present === checklist.total ? "bg-green-500/10 text-green-700" : "bg-orange-500/10 text-orange-700"
          }`}
        >
          {checklist.present}/{checklist.total}
        </span>
      </div>
      <ul className="grid gap-2 md:grid-cols-2">
        {checklist.items.map((item) => {
          const s = STATUS[item.status];
          const Icon = s.icon;
          const body = (
            <>
              <Icon weight={item.status === "present" ? "fill" : "regular"} className={`size-4 shrink-0 mt-0.5 ${s.cls}`} />
              <span className="min-w-0">
                <span className="block">{item.label}</span>
                <span className="block text-[11px] text-muted-foreground">
                  <span className={s.cls}>{s.text}</span> · {articleLabel(item.article_id)}
                </span>
              </span>
            </>
          );
          return (
            <li key={item.element_id} className="text-sm">
              {item.clause_id && item.status !== "missing" ? (
                <a href={`#clause-${item.clause_id}`} className="flex gap-2 hover:underline">{body}</a>
              ) : (
                <span className="flex gap-2">{body}</span>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
