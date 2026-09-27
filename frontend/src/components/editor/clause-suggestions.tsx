import { Button } from "@/components/ui/button";
import { CheckIcon, CircleNotchIcon, PencilSimpleIcon, PlusIcon, TrashIcon } from "@phosphor-icons/react";
import { type ClauseSuggestion } from "@/lib/mocks";
import { Input } from "../ui/input";
import { useState } from "react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

interface ClauseSuggestionsProps {
  suggestions: ClauseSuggestion[];
  onInsertClause: (clause: ClauseSuggestion) => void;
  onAskAI: (query: string) => void;
  isLoading?: boolean;
  paragraph?: string;
  insertedIds?: Set<string>;
  /** Set when the configured LLM is unreachable (PRD FR-AI-05) — disables
   * asking for more suggestions instead of letting the request fail. */
  disabledReason?: string;
}

export function ClauseSuggestions({
  suggestions,
  onInsertClause,
  onAskAI,
  isLoading = false,
  paragraph,
  insertedIds,
  disabledReason,
}: ClauseSuggestionsProps) {
  const [query, setQuery] = useState("");

  const handleAskAI = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    onAskAI(query);
    setQuery("");
  };

  return (
    <div className="flex flex-col h-full gap-4">
      {/* Header */}
      {/* <div className="p-4 border rounded-xl shadow-island bg-card shrink-0">
        <h3 className="font-semibold text-sm flex items-center gap-2">
          AI Clause Suggestions
        </h3>
      </div> */}

      <div className="h-full overflow-y-auto lg:pe-1 rounded-xl">
        <div className="space-y-3 pr-2">
          {/* Paragraph Response */}
          {paragraph && (
            <div className="p-4 border rounded-xl shadow-island bg-card border-primary/20">
              <p className="text-sm text-foreground leading-relaxed">
                {paragraph}
              </p>
            </div>
          )}

          {isLoading && (
            <div className="p-4 border rounded-xl shadow-island bg-card flex items-center justify-center gap-2 text-muted-foreground">
              <CircleNotchIcon className="size-4 animate-spin" />
              <span className="text-sm">Generating suggestions...</span>
            </div>
          )}
          {suggestions.map((suggestion) => {
            const alreadyInserted = insertedIds?.has(suggestion.id) ?? false;

            return (
              <div
                key={suggestion.id}
                className="p-4 border rounded-xl shadow-island bg-card hover:border-primary/50 transition-all space-y-1"
              >
                <h4 className="font-semibold text-sm">{suggestion.title}</h4>

                <div className="flex items-center gap-1.5 flex-wrap">
                  {suggestion.tags.map((tag, index) => (
                    <span
                      key={index}
                      className="text-xs text-muted-foreground capitalize bg-muted rounded-xs px-1.5 py-0.5"
                    >
                      {tag}
                    </span>
                  ))}
                </div>

                <p className="text-xs text-muted-foreground mb-1 line-clamp-3">
                  {suggestion.content}
                </p>

                {!alreadyInserted && suggestion.type !== "add" && (
                  <p className="text-[11px] text-muted-foreground/80 italic mb-2">
                    {suggestion.type === "remove"
                      ? "Select the existing clause in your draft, then click Remove"
                      : "Select the existing text to replace it — or it'll insert as new"}
                  </p>
                )}

                <Button
                  onClick={() => onInsertClause(suggestion)}
                  disabled={alreadyInserted}
                  size="sm"
                  variant="outline"
                  className="w-full"
                >
                  {alreadyInserted ? (
                    <>
                      <CheckIcon className="size-3 mr-1" />
                      Added
                    </>
                  ) : suggestion.type === "remove" ? (
                    <>
                      <TrashIcon className="size-3 mr-1" />
                      Remove Clause
                    </>
                  ) : suggestion.type === "add" ? (
                    <>
                      <PlusIcon className="size-3 mr-1" />
                      Add Clause
                    </>
                  ) : (
                    <>
                      <PencilSimpleIcon className="size-3 mr-1" />
                      {suggestion.type === "modify"
                        ? "Modify Clause"
                        : suggestion.type === "clarify"
                        ? "Clarify Clause"
                        : suggestion.type === "strengthen"
                        ? "Strengthen Clause"
                        : "Apply Suggestion"}
                    </>
                  )}
                </Button>
              </div>
            );
          })}

          {suggestions.length === 0 && !isLoading && (
            <div className="text-center py-8 text-muted-foreground text-sm">
              No suggestions available
            </div>
          )}
        </div>
      </div>

      <Tooltip>
        <TooltipTrigger asChild>
          <form
            onSubmit={handleAskAI}
            className="p-4 border rounded-xl shadow-island bg-card shrink-0 flex items-center gap-2"
          >
            <Input
              placeholder="Ask AI for more"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={!!disabledReason}
            />
            <Button variant="default" type="submit" disabled={!!disabledReason}>
              Ask
            </Button>
          </form>
        </TooltipTrigger>
        {disabledReason && <TooltipContent>{disabledReason}</TooltipContent>}
      </Tooltip>
    </div>
  );
}
