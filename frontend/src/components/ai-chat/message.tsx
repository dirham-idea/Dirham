import { UserIcon, WrenchIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { motion } from "motion/react";
import { RichBlockView } from "./rich-block";
import { CitationText } from "./citation-text";
import { LawSources } from "./law-sources";
import { LawyerCard } from "@/components/lawyers/lawyer-card";
import type { Message } from "./types";

interface MessageProps {
  message: Message;
}

function toolCallLabel(name: string): string {
  const labels: Record<string, string> = {
    list_my_contracts: "Looking at your contracts",
    get_contract: "Reading the contract",
    search_clauses: "Searching the clauses",
    search_policies: "Searching your policies",
    search_law: "Searching the law library",
    get_law_article: "Reading the law article",
    search_journal: "Searching the Journal Officiel",
    suggest_lawyers: "Looking for lawyers in this area",
  };
  return labels[name] || `Calling ${name}`;
}

const LAW_TOOLS = new Set(["search_law", "get_law_article", "search_journal", "suggest_lawyers"]);

function usedLaw(message: Message): boolean {
  return !!message.citations?.length || !!message.toolCalls?.some((c) => LAW_TOOLS.has(c.name));
}

export function ChatMessage({ message }: MessageProps) {
  return (
    <div
      className={`flex gap-3 ${
        message.role === "user" ? "justify-end" : "justify-start"
      }`}
    >
      {message.role === "assistant" && (
        <img src="/logo-square.svg" alt="AI" className="size-8 shrink-0" />
      )}
      <div
        className={`max-w-[80%] ${
          message.role === "user" ? "order-first" : ""
        }`}
      >
        <motion.div
          initial={{
            opacity: 0,
            x: message.role === "user" ? 20 : -20,
          }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.3, ease: "easeOut" }}
          className={`px-4 py-2 rounded-2xl ${
            message.role === "user"
              ? "bg-primary text-primary-foreground ml-auto"
              : "bg-card border shadow-island"
          }`}
        >
          {!!message.toolCalls?.length && (
            <div className="mb-2 flex flex-col gap-1" aria-live="polite">
              {message.toolCalls.map((call, index) => (
                <div
                  key={index}
                  className="flex items-center gap-1.5 text-xs text-muted-foreground"
                >
                  <WrenchIcon className="size-3" />
                  {toolCallLabel(call.name)}
                </div>
              ))}
            </div>
          )}

          <div className="text-sm" aria-live={message.isStreaming ? "polite" : undefined}>
            {message.role === "assistant" ? (
              <CitationText
                text={message.content}
                citations={message.citations}
                checking={!!message.isStreaming}
              />
            ) : (
              <p className="whitespace-pre-wrap" dir="auto">
                {message.content}
              </p>
            )}
            {message.isStreaming && (
              <span className="inline-block w-1.5 h-3.5 ml-0.5 -mb-0.5 bg-current animate-pulse" />
            )}
          </div>

          {message.error && (
            <div className="mt-2 flex items-center gap-1.5 text-xs text-destructive">
              <WarningCircleIcon className="size-3.5" />
              {message.error}
            </div>
          )}

          {message.richBlock && <RichBlockView block={message.richBlock} />}

          {!!message.citations?.length && <LawSources citations={message.citations} />}

          {!!message.lawyers?.length && (
            <div className="mt-3 border-t pt-3 space-y-2">
              <p className="text-xs font-medium text-foreground">Lawyers listed for this area of law</p>
              {message.lawyers.map((l) => (
                <LawyerCard key={l.id} lawyer={l} compact />
              ))}
              <p className="text-[11px] text-muted-foreground">
                Listed by the lawyers themselves in the Derham directory, those whose bar membership was checked first.
              </p>
            </div>
          )}

          {usedLaw(message) && !message.isStreaming && (
            <p className="mt-2 text-[11px] text-muted-foreground">
              Decision support, not legal advice. A qualified lawyer makes the decision for your case.
            </p>
          )}
        </motion.div>
        <div className="text-xs text-muted-foreground mt-1 px-1">
          {message.timestamp.toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })}
        </div>
      </div>
      {message.role === "user" && (
        <div className="size-8 rounded-full bg-muted flex items-center justify-center shrink-0">
          <UserIcon className="size-5" />
        </div>
      )}
    </div>
  );
}
