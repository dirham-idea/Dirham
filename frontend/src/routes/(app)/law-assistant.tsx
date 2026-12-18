import { useRef, useState } from "react";
import { createFileRoute, Link } from "@tanstack/react-router";
import { BriefcaseIcon } from "@phosphor-icons/react";
import { useHeader } from "@/stores/header";
import { MessageList } from "@/components/ai-chat/message-list";
import { SuggestedQuestions } from "@/components/ai-chat/suggested-questions";
import { ChatInput } from "@/components/ai-chat/chat-input";
import { LAW_QUESTIONS } from "@/components/ai-chat/constants";
import type { Message } from "@/components/ai-chat/types";
import { useChatSession } from "@/components/ai-chat/use-chat-session";
import { useAiChatDisabled } from "@/actions/hooks/use-health";

export const Route = createFileRoute("/(app)/law-assistant")({
  component: RouteComponent,
});

function welcomeMessage(): Message {
  return {
    id: "welcome",
    role: "assistant",
    content:
      "Ask any question about Algerian law, in Arabic, French or English. I answer from the law library and the Journal Officiel only: every article I rely on is quoted, checked against the official text, and opens on its real page in the Journal Officiel. When your situation needs a lawyer, I suggest lawyers listed for that area of law.",
    timestamp: new Date(),
  };
}

// Same chat engine as the contract chat, but its own conversation and its
// own tools: only the law and the lawyer directory, never a contract
// (FR-LAW-17).
function RouteComponent() {
  useHeader("Ask the law");
  const { disabled, reason } = useAiChatDisabled();
  const { messages, isSending, sendMessage, canRetry, retry } = useChatSession("law", welcomeMessage());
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
        <p className="max-w-2xl text-sm text-muted-foreground">
          General questions about Algerian law. Not about a contract of yours? This is the place; for a contract, use the
          contract chat.
        </p>
        <Link to="/lawyers" className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline">
          <BriefcaseIcon className="size-4" aria-hidden />
          Find a lawyer
        </Link>
      </div>

      <MessageList messages={messages} />

      {canRetry && (
        <div className="mb-2">
          <button onClick={retry} className="text-xs text-primary hover:underline">
            Retry
          </button>
        </div>
      )}

      <div>
        {messages.length === 1 && (
          <SuggestedQuestions
            questions={LAW_QUESTIONS}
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
          disabled={disabled}
          disabledReason={reason}
          textareaRef={textareaRef}
          placeholder="Ask a question about Algerian law, in Arabic, French or English"
        />
      </div>
    </div>
  );
}
