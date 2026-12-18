import { useHeader } from "@/stores/header";
import { createFileRoute } from "@tanstack/react-router";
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
      "Ask about your contracts and your policy library, and whether a clause holds under Algerian law. Every answer cites the clause, policy or article it comes from. For general legal questions, use Ask the law.",
    timestamp: new Date(),
  };
}

function RouteComponent() {
  useHeader("Contract chat");
  const { contract: contractId } = Route.useSearch();
  const navigate = Route.useNavigate();
  const { disabled: chatDisabled, reason: chatDisabledReason } = useAiChatDisabled();

  const { messages, isSending, sendMessage, canRetry, retry } = useChatSession("contracts", welcomeMessage(), contractId);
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
      <div className="flex items-center justify-between gap-3 mb-3">
        <p className="text-sm text-muted-foreground">Ask about</p>
        <ContractPicker
          contractId={contractId}
          onChange={(id) => navigate({ search: { contract: id } })}
        />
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
        />
      </div>
    </div>
  );
}
