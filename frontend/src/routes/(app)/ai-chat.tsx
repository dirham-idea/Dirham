import { useHeader } from "@/stores/header";
import { createFileRoute } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { MessageList } from "@/components/ai-chat/message-list";
import { SuggestedQuestions } from "@/components/ai-chat/suggested-questions";
import { ChatInput } from "@/components/ai-chat/chat-input";
import { ContractPicker } from "@/components/ai-chat/contract-picker";
import { parseRichBlock } from "@/components/ai-chat/parse-rich-block";
import type { Message, ToolCallTrace } from "@/components/ai-chat/types";
import { chatActions } from "@/actions/chat";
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
      "Ask about Algerian law, your contracts or your policy library. Every answer cites the article, clause or policy it comes from, and each law citation is checked against the official text.",
    timestamp: new Date(),
  };
}

function RouteComponent() {
  useHeader("AI chat");
  const { contract: contractId } = Route.useSearch();
  const navigate = Route.useNavigate();
  const { disabled: chatDisabled, reason: chatDisabledReason } = useAiChatDisabled();

  const [messages, setMessages] = useState<Message[]>([welcomeMessage()]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const sendMessage = async (text: string) => {
    if (!text || isSending) return;

    const userMessage: Message = {
      id: `u-${Date.now()}`,
      role: "user",
      content: text,
      timestamp: new Date(),
    };
    const assistantId = `a-${Date.now()}`;
    const assistantMessage: Message = {
      id: assistantId,
      role: "assistant",
      content: "",
      timestamp: new Date(),
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    setIsSending(true);

    let rawContent = "";
    const toolCalls: ToolCallTrace[] = [];

    const updateAssistant = (patch: Partial<Message>) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantId ? { ...m, ...patch } : m))
      );
    };

    try {
      for await (const event of chatActions.streamChat(text, contractId)) {
        if (event.type === "tool_call" && event.name) {
          toolCalls.push({ name: event.name, arguments: event.arguments });
          updateAssistant({ toolCalls: [...toolCalls] });
        } else if (event.type === "citations") {
          updateAssistant({ citations: event.citations ?? [] });
        } else if (event.type === "token" && event.text) {
          rawContent += event.text;
          const { text: displayText, richBlock } = parseRichBlock(rawContent);
          updateAssistant({ content: displayText, richBlock: richBlock ?? undefined });
        } else if (event.type === "error") {
          updateAssistant({
            isStreaming: false,
            error: event.message || "The assistant couldn't answer that.",
          });
        } else if (event.type === "done") {
          const { text: displayText, richBlock } = parseRichBlock(rawContent);
          updateAssistant({
            content: displayText || "I couldn't find anything to answer that.",
            richBlock: richBlock ?? undefined,
            isStreaming: false,
          });
        }
      }
    } catch (err) {
      updateAssistant({
        isStreaming: false,
        error: err instanceof Error ? err.message : "The assistant couldn't answer that.",
      });
    } finally {
      setIsSending(false);
    }
  };

  const handleSend = () => {
    const text = input.trim();
    if (!text) return;
    setInput("");
    void sendMessage(text);
  };

  const handleRetry = () => {
    // Drops the failed assistant turn and resends the same user text.
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    setMessages((prev) => prev.filter((m) => m.id !== messages[messages.length - 1].id));
    void sendMessage(lastUser.content);
  };

  const lastMessage = messages[messages.length - 1];
  const showRetry = lastMessage?.role === "assistant" && !!lastMessage.error;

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

      {showRetry && (
        <div className="mb-2">
          <button
            onClick={handleRetry}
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
