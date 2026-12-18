import { useHeader } from "@/stores/header";
import { createFileRoute, Link } from "@tanstack/react-router";
import { BriefcaseIcon } from "@phosphor-icons/react";
import { useRef, useState } from "react";
import { MessageList } from "@/components/ai-chat/message-list";
import { SuggestedQuestions } from "@/components/ai-chat/suggested-questions";
import { ChatInput } from "@/components/ai-chat/chat-input";
import { ContractPicker } from "@/components/ai-chat/contract-picker";
import type { Message } from "@/components/ai-chat/types";
import { useChatSession } from "@/components/ai-chat/use-chat-session";
import { useAiChatDisabled } from "@/actions/hooks/use-health";

export const Route = createFileRoute("/(app)/ai-chat")({
  validateSearch: (search: Record<string, unknown>): { contract?: string } => ({
    contract: typeof search.contract === "string" ? search.contract : undefined,
  }),
  component: RouteComponent,
});

function welcomeMessage(): Message {
  return {
    id: "welcome",
    role: "assistant",
    content:
      "Ask about your contracts and policies, or any question about Algerian law, in Arabic, French or English. Every answer cites the clause, policy or article it comes from, and each article opens on its real page of the Journal Officiel. When your situation needs a lawyer, I suggest lawyers listed for that area of law.",
    timestamp: new Date(),
  };
}

function RouteComponent() {
  useHeader("Assistant");
  const { contract: contractId } = Route.useSearch();
  const navigate = Route.useNavigate();
  const { disabled: chatDisabled, reason: chatDisabledReason } = useAiChatDisabled();

  const { messages, isSending, sendMessage, canRetry, retry } = useChatSession(welcomeMessage(), contractId);
  const [input, setInput] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = () => {
    const text = input.trim();
    if (!text) return;
    setInput("");
    void sendMessage(text);
  };

  return (
    <div className="h-[calc(95vh-5rem)] flex flex-col">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <p className="text-sm text-muted-foreground">Ask about</p>
          <ContractPicker
            contractId={contractId}
            onChange={(id) => navigate({ search: { contract: id } })}
          />
        </div>
        <Link to="/lawyers" className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline">
          <BriefcaseIcon className="size-4" aria-hidden />
          Find a lawyer
        </Link>
      </div>

      <MessageList messages={messages} />

      {canRetry && (
        <div className="mb-2">
          <button
            onClick={retry}
            className="text-xs text-primary hover:underline"
          >
            Retry
          </button>
        </div>
      )}

      <div>
        {messages.length === 1 && (
          <SuggestedQuestions
            withContract={!!contractId}
            onSelect={(question) => {
              setInput(question);
              textareaRef.current?.focus();
            }}
          />
        )}

        <ChatInput
          input={input}
          setInput={setInput}
          onSend={handleSend}
          isSending={isSending}
          disabled={chatDisabled}
          disabledReason={chatDisabledReason}
          textareaRef={textareaRef}
          placeholder="Ask about a contract or about Algerian law, in Arabic, French or English"
        />
      </div>
    </div>
  );
}
