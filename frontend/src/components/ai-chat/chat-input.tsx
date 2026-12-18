import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { PaperPlaneTiltIcon } from "@phosphor-icons/react";

interface ChatInputProps {
  input: string;
  setInput: (value: string) => void;
  onSend: () => void;
  isSending: boolean;
  disabled?: boolean;
  disabledReason?: string;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  placeholder?: string;
}

export function ChatInput({
  input,
  setInput,
  onSend,
  isSending,
  disabled,
  disabledReason,
  textareaRef,
  placeholder = "Ask about your contracts or policies",
}: ChatInputProps) {
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSend();
    }
  };

  const sendButton = (
    <Button
      onClick={onSend}
      disabled={!input.trim() || isSending || disabled}
      className="shrink-0"
      aria-label="Send"
      title="Send"
    >
      <PaperPlaneTiltIcon className="size-4" />
    </Button>
  );

  return (
    <div className="flex gap-2">
      <Textarea
        ref={textareaRef}
        placeholder={
          disabled ? (disabledReason ?? "AI chat is unavailable right now") : placeholder
        }
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        rows={2}
        dir="auto"
        disabled={disabled}
        className="resize-none bg-card!"
      />
      {disabled && disabledReason ? (
        <Tooltip>
          <TooltipTrigger asChild>{sendButton}</TooltipTrigger>
          <TooltipContent>{disabledReason}</TooltipContent>
        </Tooltip>
      ) : (
        sendButton
      )}
    </div>
  );
}
