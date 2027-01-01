import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { CodeIcon, LinkSimpleIcon, ListBulletsIcon, ParagraphIcon, QuotesIcon, TextBIcon, TextItalicIcon, TextUnderlineIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/utils";
import { MarkdownPreview } from "@/components/editor/markdown-preview";

interface TextEditorProps {
  content: string;
  onContentChange: (content: string) => void;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  /** Sits on a ContractPaper: no frame of its own, the paper's type. */
  paper?: boolean;
}

export function TextEditor({
  content,
  onContentChange,
  textareaRef,
  paper = false,
}: TextEditorProps) {
  const [mode, setMode] = useState<"write" | "preview">("write");

  const wordCount = content
    .split(/\s+/)
    .filter((word) => word.length > 0).length;
  const charCount = content.length;

  const applySelectionUpdate = (
    newContent: string,
    selStart: number,
    selEnd: number
  ) => {
    onContentChange(newContent);
    requestAnimationFrame(() => {
      const el = textareaRef.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(selStart, selEnd);
    });
  };

  const wrapSelection = (before: string, after: string, placeholder: string) => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const hasSelection = end > start;
    const selected = hasSelection ? content.slice(start, end) : placeholder;

    const newContent =
      content.slice(0, start) + before + selected + after + content.slice(end);
    const selStart = start + before.length;
    applySelectionUpdate(newContent, selStart, selStart + selected.length);
  };

  const getLineRange = (start: number, end: number) => {
    const lineStart = content.lastIndexOf("\n", start - 1) + 1;
    const nextBreak = content.indexOf("\n", end);
    const lineEnd = nextBreak === -1 ? content.length : nextBreak;
    return { lineStart, lineEnd };
  };

  const prefixLines = (prefix: string) => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const { lineStart, lineEnd } = getLineRange(start, end);
    const block = content.slice(lineStart, lineEnd);
    const prefixed = block
      .split("\n")
      .map((line) => (line.startsWith(prefix) ? line : prefix + line))
      .join("\n");

    const newContent = content.slice(0, lineStart) + prefixed + content.slice(lineEnd);
    const delta = prefixed.length - block.length;
    applySelectionUpdate(newContent, lineStart, lineEnd + delta);
  };

  const clearLinePrefix = () => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const { lineStart, lineEnd } = getLineRange(start, end);
    const block = content.slice(lineStart, lineEnd);
    const cleared = block
      .split("\n")
      .map((line) => line.replace(/^(#{1,6}\s+|>\s+|-\s+)/, ""))
      .join("\n");

    const newContent = content.slice(0, lineStart) + cleared + content.slice(lineEnd);
    applySelectionUpdate(newContent, lineStart, lineStart + cleared.length);
  };

  const insertCodeBlock = () => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const hasSelection = end > start;
    const selected = hasSelection ? content.slice(start, end) : "code";
    const before = "```\n";
    const after = "\n```";

    const newContent =
      content.slice(0, start) + before + selected + after + content.slice(end);
    const selStart = start + before.length;
    applySelectionUpdate(newContent, selStart, selStart + selected.length);
  };

  const insertLink = () => {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const hasSelection = end > start;
    const label = hasSelection ? content.slice(start, end) : "link text";
    const prefix = `[${label}](`;
    const url = "https://";

    const newContent = content.slice(0, start) + prefix + url + ")" + content.slice(end);
    const urlStart = start + prefix.length;
    applySelectionUpdate(newContent, urlStart, urlStart + url.length);
  };

  const handleBlockTypeChange = (value: string) => {
    switch (value) {
      case "title":
        prefixLines("# ");
        break;
      case "blockquote":
        prefixLines("> ");
        break;
      case "code":
        insertCodeBlock();
        break;
      case "link":
        insertLink();
        break;
      default:
        clearLinePrefix();
    }
  };

  return (
    <div className={paper ? "" : "p-3 border rounded-xl shadow-island bg-card"}>
      <div
        className={cn(
          "flex items-center gap-2 flex-wrap mb-2",
          paper && "sticky top-0 z-10 -mx-6 sm:-mx-10 px-6 sm:px-10 py-2 mb-4 bg-card/95 backdrop-blur border-b"
        )}
      >
        <div className="flex items-center rounded-lg border p-0.5 bg-muted/60">
          <button
            type="button"
            onClick={() => setMode("write")}
            className={cn(
              "px-3 py-1 text-xs font-medium rounded-md transition-colors",
              mode === "write"
                ? "bg-card shadow-xs text-foreground"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            Write
          </button>
          <button
            type="button"
            onClick={() => setMode("preview")}
            className={cn(
              "px-3 py-1 text-xs font-medium rounded-md transition-colors",
              mode === "preview"
                ? "bg-card shadow-xs text-foreground"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            Preview
          </button>
        </div>

        {mode === "write" && (
          <>
            <div className="w-px h-6 bg-border" />
            <Button
              type="button"
              variant="outline"
              size="sm"
              title="Bold"
              onClick={() => wrapSelection("**", "**", "bold text")}
            >
              <TextBIcon className="size-4" />
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              title="Italic"
              onClick={() => wrapSelection("*", "*", "italic text")}
            >
              <TextItalicIcon className="size-4" />
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              title="Underline"
              onClick={() => wrapSelection("<u>", "</u>", "underlined text")}
            >
              <TextUnderlineIcon className="size-4" />
            </Button>
            <div className="w-px h-6 bg-border" />
            <Button
              type="button"
              variant="outline"
              size="sm"
              title="List"
              onClick={() => prefixLines("- ")}
            >
              <ListBulletsIcon className="size-4" />
            </Button>
            <div className="w-px h-6 bg-border" />
            <Select value="paragraph" onValueChange={handleBlockTypeChange}>
              <SelectTrigger className="bg-muted/80!">
                <SelectValue placeholder="Select a template" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="title">Title</SelectItem>
                <SelectItem value="paragraph">
                  <ParagraphIcon /> Paragraph
                </SelectItem>
                <SelectItem value="blockquote">
                  <QuotesIcon /> Blockquote
                </SelectItem>
                <SelectItem value="code">
                  <CodeIcon /> Code
                </SelectItem>
                <SelectItem value="link">
                  <LinkSimpleIcon /> Link
                </SelectItem>
              </SelectContent>
            </Select>
          </>
        )}

        <span className="text-xs text-muted-foreground ml-auto">
          {wordCount} words • {charCount} characters
        </span>
      </div>

      {mode === "write" ? (
        <Textarea
          ref={textareaRef}
          placeholder="Start drafting your contract. Suggestions appear as you write."
          value={content}
          onChange={(e) => onContentChange(e.target.value)}
          className={cn(
            paper
              ? "min-h-[60vh] field-sizing-content resize-none border-0! shadow-none! px-0 font-serif text-[15px]! leading-7 focus-visible:ring-0 ring-0! bg-transparent!"
              : "min-h-[250px] h-[calc(95vh-30.5rem)] text-sm border-border focus-visible:ring-0 focus:border-border ring-0! bg-muted/80!"
          )}
        />
      ) : (
        <div className={cn(paper ? "min-h-[60vh] font-serif" : "min-h-[250px] h-[calc(95vh-30.5rem)] overflow-y-auto rounded-md border border-border bg-muted/80 p-4")}>
          <MarkdownPreview content={content} />
        </div>
      )}
    </div>
  );
}
