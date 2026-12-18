import { useState } from "react";
import { chatActions, type ChatMode, type ChatTurn } from "@/actions/chat";
import { parseRichBlock } from "./parse-rich-block";
import type { Message, ToolCallTrace } from "./types";

// Earlier turns sent with each question so a follow-up has its context; the
// backend caps them too.
const HISTORY_TURNS = 10;

/** One chat conversation, streamed from /chat/stream. Shared by the
 * contract chat and the law assistant, which differ only in `mode`. */
export function useChatSession(mode: ChatMode, welcome: Message, contractId?: string) {
  const [messages, setMessages] = useState<Message[]>([welcome]);
  const [isSending, setIsSending] = useState(false);

  const sendMessage = async (text: string, base: Message[] = messages) => {
    if (!text || isSending) return;

    const history: ChatTurn[] = base
      .filter((m) => m.id !== welcome.id && !m.error && m.content)
      .slice(-HISTORY_TURNS)
      .map((m) => ({ role: m.role, content: m.content }));

    const now = Date.now();
    const assistantId = `a-${now}`;
    setMessages([
      ...base,
      { id: `u-${now}`, role: "user", content: text, timestamp: new Date() },
      { id: assistantId, role: "assistant", content: "", timestamp: new Date(), isStreaming: true },
    ]);
    setIsSending(true);

    let rawContent = "";
    const toolCalls: ToolCallTrace[] = [];
    const updateAssistant = (patch: Partial<Message>) =>
      setMessages((prev) => prev.map((m) => (m.id === assistantId ? { ...m, ...patch } : m)));

    try {
      for await (const event of chatActions.streamChat(text, { contractId, mode, history })) {
        if (event.type === "tool_call" && event.name) {
          toolCalls.push({ name: event.name, arguments: event.arguments });
          updateAssistant({ toolCalls: [...toolCalls] });
        } else if (event.type === "citations") {
          updateAssistant({ citations: event.citations ?? [] });
        } else if (event.type === "lawyers") {
          updateAssistant({ lawyers: event.lawyers ?? [] });
        } else if (event.type === "token" && event.text) {
          rawContent += event.text;
          const { text: displayText, richBlock } = parseRichBlock(rawContent);
          updateAssistant({ content: displayText, richBlock: richBlock ?? undefined });
        } else if (event.type === "error") {
          updateAssistant({ isStreaming: false, error: event.message || "The assistant couldn't answer that." });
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

  const lastMessage = messages[messages.length - 1];
  const canRetry = lastMessage?.role === "assistant" && !!lastMessage.error;
  const retry = () => {
    // Drops the failed assistant turn and its question, then asks again.
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (!lastUser) return;
    void sendMessage(lastUser.content, messages.slice(0, messages.lastIndexOf(lastUser)));
  };

  return { messages, isSending, sendMessage: (text: string) => sendMessage(text), canRetry, retry };
}
