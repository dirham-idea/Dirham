import type { ReactNode } from "react";

// A tiny renderer scoped to exactly the markdown subset the editor's
// toolbar produces. Deliberately not `dangerouslySetInnerHTML` — this is
// user-typed/pasted contract text, so everything is built as React nodes
// and unrecognized text is always rendered as an escaped text node.

function parseInline(text: string): ReactNode[] {
  const pattern =
    /\*\*(.+?)\*\*|\*(.+?)\*|<u>(.+?)<\/u>|`(.+?)`|\[(.+?)\]\((.+?)\)/g;
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }

    const [full, bold, italic, underline, code, linkText, linkUrl] = match;

    if (bold !== undefined) {
      nodes.push(<strong key={key++}>{bold}</strong>);
    } else if (italic !== undefined) {
      nodes.push(<em key={key++}>{italic}</em>);
    } else if (underline !== undefined) {
      nodes.push(<u key={key++}>{underline}</u>);
    } else if (code !== undefined) {
      nodes.push(
        <code key={key++} className="px-1 py-0.5 rounded bg-muted text-xs">
          {code}
        </code>
      );
    } else if (linkText !== undefined && linkUrl !== undefined) {
      const isSafe = /^https?:\/\//.test(linkUrl) || linkUrl.startsWith("/");
      nodes.push(
        isSafe ? (
          <a
            key={key++}
            href={linkUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="text-primary underline underline-offset-2"
          >
            {linkText}
          </a>
        ) : (
          `[${linkText}](${linkUrl})`
        )
      );
    }

    lastIndex = match.index + full.length;
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

interface Block {
  type: "heading" | "blockquote" | "list" | "code" | "paragraph";
  lines: string[];
}

function parseBlocks(content: string): Block[] {
  const lines = content.split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim() === "") {
      i++;
      continue;
    }

    if (line.startsWith("```")) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      i++; // skip closing fence
      blocks.push({ type: "code", lines: codeLines });
      continue;
    }

    if (/^#{1,6}\s+/.test(line)) {
      blocks.push({ type: "heading", lines: [line.replace(/^#{1,6}\s+/, "")] });
      i++;
      continue;
    }

    if (line.startsWith("> ")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].startsWith("> ")) {
        quoteLines.push(lines[i].slice(2));
        i++;
      }
      blocks.push({ type: "blockquote", lines: quoteLines });
      continue;
    }

    if (line.startsWith("- ")) {
      const listLines: string[] = [];
      while (i < lines.length && lines[i].startsWith("- ")) {
        listLines.push(lines[i].slice(2));
        i++;
      }
      blocks.push({ type: "list", lines: listLines });
      continue;
    }

    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !lines[i].startsWith("```") &&
      !/^#{1,6}\s+/.test(lines[i]) &&
      !lines[i].startsWith("> ") &&
      !lines[i].startsWith("- ")
    ) {
      paraLines.push(lines[i]);
      i++;
    }
    blocks.push({ type: "paragraph", lines: paraLines });
  }

  return blocks;
}

export function MarkdownPreview({ content }: { content: string }) {
  if (!content.trim()) {
    return (
      <p className="text-sm text-muted-foreground italic">
        Nothing to preview yet — start writing to see it here.
      </p>
    );
  }

  const blocks = parseBlocks(content);

  return (
    <div className="max-w-none space-y-3 text-sm leading-relaxed">
      {blocks.map((block, i) => {
        switch (block.type) {
          case "heading":
            return (
              <h2 key={i} className="text-lg font-bold">
                {parseInline(block.lines[0])}
              </h2>
            );
          case "blockquote":
            return (
              <blockquote
                key={i}
                className="border-l-2 border-primary/40 pl-3 text-muted-foreground italic space-y-1"
              >
                {block.lines.map((line, j) => (
                  <p key={j}>{parseInline(line)}</p>
                ))}
              </blockquote>
            );
          case "list":
            return (
              <ul key={i} className="list-disc pl-5 space-y-1">
                {block.lines.map((line, j) => (
                  <li key={j}>{parseInline(line)}</li>
                ))}
              </ul>
            );
          case "code":
            return (
              <pre
                key={i}
                className="bg-muted rounded-lg p-3 text-xs overflow-x-auto"
              >
                <code>{block.lines.join("\n")}</code>
              </pre>
            );
          case "paragraph":
          default:
            return (
              <p key={i} className="whitespace-pre-wrap">
                {block.lines.map((line, j) => (
                  <span key={j}>
                    {parseInline(line)}
                    {j < block.lines.length - 1 && <br />}
                  </span>
                ))}
              </p>
            );
        }
      })}
    </div>
  );
}
