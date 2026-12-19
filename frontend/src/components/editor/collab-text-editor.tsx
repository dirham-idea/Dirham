import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { EditorState, EditorSelection } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown } from "@codemirror/lang-markdown";
import { yCollab } from "y-codemirror.next";
import {
  CircleNotchIcon,
  CodeIcon,
  LinkSimpleIcon,
  ListBulletsIcon,
  ParagraphIcon,
  QuotesIcon,
  TextBIcon,
  TextItalicIcon,
  TextUnderlineIcon,
  WarningCircleIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { MarkdownPreview } from "@/components/editor/markdown-preview";
import { api } from "@/actions/api";
import {
  collabRoomUrl,
  createCollabConnection,
  cursorColorFor,
  type CollabStatus,
} from "@/lib/collab-ws";

// FR-COL-08/09 (#85): CodeMirror 6 bound to the contract's shared Y.Text
// over the collab room WebSocket, replacing the plain <Textarea>. All the
// toolbar commands below operate on CodeMirror's EditorView/selection API
// (view.dispatch(state.changeByRange(...))) instead of the old raw
// textareaRef.current.selectionStart/End splicing — that API doesn't exist
// on a CodeMirror view, and even if it did, mutating .value directly would
// bypass Yjs entirely and never reach other collaborators.

function wrapSelection(view: EditorView, before: string, after: string, placeholder: string) {
  view.dispatch(
    view.state.changeByRange((range) => {
      const selected = range.empty ? placeholder : view.state.sliceDoc(range.from, range.to);
      const insert = before + selected + after;
      return {
        changes: { from: range.from, to: range.to, insert },
        range: EditorSelection.range(range.from + before.length, range.from + before.length + selected.length),
      };
    })
  );
  view.focus();
}

function prefixLines(view: EditorView, prefix: string) {
  view.dispatch(
    view.state.changeByRange((range) => {
      const startLine = view.state.doc.lineAt(range.from);
      const endLine = view.state.doc.lineAt(range.to);
      const block = view.state.sliceDoc(startLine.from, endLine.to);
      const prefixed = block
        .split("\n")
        .map((line) => (line.startsWith(prefix) ? line : prefix + line))
        .join("\n");
      return {
        changes: { from: startLine.from, to: endLine.to, insert: prefixed },
        range: EditorSelection.range(startLine.from, startLine.from + prefixed.length),
      };
    })
  );
  view.focus();
}

function clearLinePrefix(view: EditorView) {
  view.dispatch(
    view.state.changeByRange((range) => {
      const startLine = view.state.doc.lineAt(range.from);
      const endLine = view.state.doc.lineAt(range.to);
      const block = view.state.sliceDoc(startLine.from, endLine.to);
      const cleared = block
        .split("\n")
        .map((line) => line.replace(/^(#{1,6}\s+|>\s+|-\s+)/, ""))
        .join("\n");
      return {
        changes: { from: startLine.from, to: endLine.to, insert: cleared },
        range: EditorSelection.range(startLine.from, startLine.from + cleared.length),
      };
    })
  );
  view.focus();
}

function insertCodeBlock(view: EditorView) {
  wrapSelection(view, "```\n", "\n```", "code");
}

function insertLink(view: EditorView) {
  view.dispatch(
    view.state.changeByRange((range) => {
      const label = range.empty ? "link text" : view.state.sliceDoc(range.from, range.to);
      const url = "https://";
      const prefix = `[${label}](`;
      const insert = prefix + url + ")";
      const urlStart = range.from + prefix.length;
      return {
        changes: { from: range.from, to: range.to, insert },
        range: EditorSelection.range(urlStart, urlStart + url.length),
      };
    })
  );
  view.focus();
}

function handleBlockTypeChange(view: EditorView, value: string) {
  switch (value) {
    case "title":
      prefixLines(view, "# ");
      break;
    case "blockquote":
      prefixLines(view, "> ");
      break;
    case "code":
      insertCodeBlock(view);
      break;
    case "link":
      insertLink(view);
      break;
    default:
      clearLinePrefix(view);
  }
}

export interface CollabEditorHandle {
  hasSelection(): boolean;
  removeSelection(): void;
  replaceSelection(text: string): void;
  appendText(text: string): void;
  setContent(text: string): void;
  focus(): void;
}

interface Collaborator {
  id: string;
  name: string;
}

interface CollabTextEditorProps {
  contractId: string;
  /** The contract's last-saved content — shown read-only if the room denies write access (viewer-only role). */
  initialContent: string;
  collaborator: Collaborator;
  onContentChange: (content: string) => void;
  /** Sits on a ContractPaper: no frame of its own, the paper's type. */
  paper?: boolean;
}

// On the paper the text reads like the document it is, and grows with it.
const PAPER_AREA =
  "min-h-[60vh] [&_.cm-scroller]:font-serif! [&_.cm-content]:text-[15px]! [&_.cm-content]:leading-7! [&_.cm-editor]:outline-none! [&_.cm-editor]:bg-transparent! [&_.cm-gutters]:hidden";
const BOX_AREA = "min-h-[250px] h-[calc(95vh-30.5rem)] overflow-y-auto rounded-md border border-border";

const STATUS_LABEL: Record<CollabStatus, string> = {
  connecting: "Connecting…",
  live: "Live",
  reconnecting: "Reconnecting…",
  denied: "View only",
  closed: "Disconnected",
};

export const CollabTextEditor = forwardRef<CollabEditorHandle, CollabTextEditorProps>(
  function CollabTextEditor({ contractId, initialContent, collaborator, onContentChange, paper = false }, ref) {
    const [mode, setMode] = useState<"write" | "preview">("write");
    const [docText, setDocText] = useState("");
    const [status, setStatus] = useState<CollabStatus>("connecting");
    const [peers, setPeers] = useState<{ name: string; color: string }[]>([]);
    // The editor opens only once the room's text has arrived (see onSynced).
    const [synced, setSynced] = useState(false);

    const editorParentRef = useRef<HTMLDivElement | null>(null);
    const viewRef = useRef<EditorView | null>(null);
    const connectionRef = useRef<ReturnType<typeof createCollabConnection> | null>(null);

    // One CRDT connection per contract for the lifetime of this component —
    // independent of write/preview mode so switching tabs never drops sync.
    useEffect(() => {
      const connection = createCollabConnection(collabRoomUrl(api.baseUrl, contractId));
      connectionRef.current = connection;
      connection.awareness.setLocalStateField("user", {
        name: collaborator.name,
        color: cursorColorFor(collaborator.id),
      });

      const ytext = connection.doc.getText("content");
      const syncText = () => {
        const value = ytext.toString();
        setDocText(value);
        onContentChange(value);
      };
      ytext.observe(syncText);

      const syncPeers = () => {
        const others = [...connection.awareness.getStates().entries()].filter(
          ([clientId]) => clientId !== connection.awareness.clientID
        );
        setPeers(
          others
            .map(([, state]) => state.user)
            .filter((user): user is { name: string; color: string } => !!user?.name)
        );
      };
      connection.awareness.on("change", syncPeers);

      const unsubscribeStatus = connection.onStatus(setStatus);
      // CodeMirror reads "\r\n" as one line break while the Y.Text counts two
      // characters, so with "\r" in the room every edit lands at a shifted
      // offset and garbles the text. Rooms seeded before the backend
      // normalized line endings still hold it: rewrite them once, as soon as
      // the server's state is in and before CodeMirror binds to it.
      const unsubscribeSynced = connection.onSynced(() => {
        const raw = ytext.toString();
        if (raw.includes("\r")) {
          connection.doc.transact(() => {
            ytext.delete(0, ytext.length);
            ytext.insert(0, raw.replace(/\r\n?/g, "\n"));
          });
        }
        setSynced(true);
      });

      connection.connect();

      return () => {
        unsubscribeStatus();
        unsubscribeSynced();
        connection.awareness.off("change", syncPeers);
        ytext.unobserve(syncText);
        connection.disconnect();
        connectionRef.current = null;
      };
      // contractId is the only thing that should ever tear down and
      // reopen this room's connection — collaborator identity is stable
      // for a logged-in session.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [contractId]);

    // The CodeMirror view itself: mounted only in write mode with write
    // access, and rebuilt if either flips — everything it renders (sync,
    // remote cursors) comes from the same long-lived Y.Doc/awareness above,
    // so a remount here never loses or duplicates content.
    useEffect(() => {
      const connection = connectionRef.current;
      if (mode !== "write" || status === "denied" || !synced || !editorParentRef.current || !connection) {
        return;
      }
      const ytext = connection.doc.getText("content");
      const view = new EditorView({
        parent: editorParentRef.current,
        state: EditorState.create({
          doc: ytext.toString(),
          extensions: [
            history(),
            keymap.of([...defaultKeymap, ...historyKeymap]),
            markdown(),
            EditorView.lineWrapping,
            yCollab(ytext, connection.awareness, { undoManager: false }),
            EditorView.theme({
              "&": { fontSize: "0.875rem" },
              "&.cm-focused": { outline: "none" },
              ".cm-content": { fontFamily: "inherit", padding: "0.75rem" },
              ".cm-scroller": { fontFamily: "inherit", overflow: "auto" },
            }),
          ],
        }),
      });
      viewRef.current = view;

      return () => {
        view.destroy();
        viewRef.current = null;
      };
    }, [mode, status === "denied", synced]); // eslint-disable-line react-hooks/exhaustive-deps

    useImperativeHandle(
      ref,
      () => ({
        hasSelection() {
          const view = viewRef.current;
          if (!view) return false;
          const { from, to } = view.state.selection.main;
          return to > from;
        },
        removeSelection() {
          const view = viewRef.current;
          if (!view) return;
          const { from, to } = view.state.selection.main;
          view.dispatch({ changes: { from, to, insert: "" } });
          view.focus();
        },
        replaceSelection(text) {
          const view = viewRef.current;
          if (!view) return;
          const { from, to } = view.state.selection.main;
          view.dispatch({
            changes: { from, to, insert: text },
            selection: EditorSelection.range(from, from + text.length),
          });
          view.focus();
        },
        appendText(text) {
          // Falls back to editing the Y.Text directly (instead of going
          // through the CodeMirror view) when there's no mounted view to
          // dispatch a transaction against — e.g. called from Preview mode,
          // where the view is intentionally unmounted. yCollab's own sync
          // plugin picks up the change the next time Write mode mounts.
          const view = viewRef.current;
          if (view) {
            const end = view.state.doc.length;
            const insert = (end > 0 ? "\n\n" : "") + text;
            view.dispatch({
              changes: { from: end, to: end, insert },
              selection: EditorSelection.cursor(end + insert.length),
              scrollIntoView: true,
            });
            view.focus();
            return;
          }
          const ytext = connectionRef.current?.doc.getText("content");
          if (!ytext) return;
          const end = ytext.length;
          ytext.insert(end, (end > 0 ? "\n\n" : "") + text);
        },
        setContent(text) {
          const view = viewRef.current;
          if (view) {
            view.dispatch({
              changes: { from: 0, to: view.state.doc.length, insert: text },
            });
            view.focus();
            return;
          }
          const ytext = connectionRef.current?.doc.getText("content");
          if (!ytext) return;
          ytext.delete(0, ytext.length);
          ytext.insert(0, text);
        },
        focus() {
          viewRef.current?.focus();
        },
      }),
      []
    );

    const wordCount = docText.split(/\s+/).filter((word) => word.length > 0).length;
    const charCount = docText.length;
    const toolbarDisabled = mode !== "write" || status === "denied" || !viewRef.current;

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
                mode === "write" ? "bg-card shadow-xs text-foreground" : "text-muted-foreground hover:text-foreground"
              )}
            >
              Write
            </button>
            <button
              type="button"
              onClick={() => setMode("preview")}
              className={cn(
                "px-3 py-1 text-xs font-medium rounded-md transition-colors",
                mode === "preview" ? "bg-card shadow-xs text-foreground" : "text-muted-foreground hover:text-foreground"
              )}
            >
              Preview
            </button>
          </div>

          {mode === "write" && (
            <>
              <div className="w-px h-6 bg-border" />
              <Button type="button" variant="outline" size="sm" title="Bold" disabled={toolbarDisabled}
                onClick={() => viewRef.current && wrapSelection(viewRef.current, "**", "**", "bold text")}>
                <TextBIcon className="size-4" />
              </Button>
              <Button type="button" variant="outline" size="sm" title="Italic" disabled={toolbarDisabled}
                onClick={() => viewRef.current && wrapSelection(viewRef.current, "*", "*", "italic text")}>
                <TextItalicIcon className="size-4" />
              </Button>
              <Button type="button" variant="outline" size="sm" title="Underline" disabled={toolbarDisabled}
                onClick={() => viewRef.current && wrapSelection(viewRef.current, "<u>", "</u>", "underlined text")}>
                <TextUnderlineIcon className="size-4" />
              </Button>
              <div className="w-px h-6 bg-border" />
              <Button type="button" variant="outline" size="sm" title="List" disabled={toolbarDisabled}
                onClick={() => viewRef.current && prefixLines(viewRef.current, "- ")}>
                <ListBulletsIcon className="size-4" />
              </Button>
              <div className="w-px h-6 bg-border" />
              <Select
                value="paragraph"
                onValueChange={(value) => viewRef.current && handleBlockTypeChange(viewRef.current, value)}
                disabled={toolbarDisabled}
              >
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

          <span className="text-xs text-muted-foreground ml-auto flex items-center gap-3">
            {peers.length > 0 && (
              <span className="flex items-center gap-1.5">
                {peers.map((peer, i) => (
                  <span
                    key={`${peer.name}-${i}`}
                    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-medium"
                    style={{ backgroundColor: `${peer.color}22`, color: peer.color }}
                  >
                    <span className="size-1.5 rounded-full" style={{ backgroundColor: peer.color }} />
                    {peer.name}
                  </span>
                ))}
              </span>
            )}
            <span
              className={cn(
                "inline-flex items-center gap-1",
                status === "live" && "text-green-600",
                status === "denied" && "text-destructive",
                (status === "connecting" || status === "reconnecting") && "text-amber-600"
              )}
            >
              {(status === "connecting" || status === "reconnecting") && (
                <CircleNotchIcon className="size-3 animate-spin" />
              )}
              {status === "denied" && <WarningCircleIcon className="size-3" />}
              {STATUS_LABEL[status]}
            </span>
            {wordCount} words • {charCount} characters
          </span>
        </div>

        {mode === "write" ? (
          status === "denied" ? (
            <div className={cn(paper ? PAPER_AREA + " font-serif text-[15px] leading-7" : BOX_AREA + " bg-muted/50 p-4 text-sm", "whitespace-pre-wrap opacity-80")}>
              {initialContent || "You don't have permission to edit this contract."}
            </div>
          ) : (
            <div className="relative">
              <div
                ref={editorParentRef}
                className={cn(paper ? PAPER_AREA : BOX_AREA + " bg-muted/80 [&_.cm-editor]:h-full [&_.cm-editor]:outline-none")}
              />
              {!synced && (
                <p className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">
                  Loading the shared text…
                </p>
              )}
            </div>
          )
        ) : (
          <div className={cn(paper ? PAPER_AREA + " font-serif" : BOX_AREA + " bg-muted/80 p-4")}>
            <MarkdownPreview content={status === "denied" ? initialContent : docText} />
          </div>
        )}
      </div>
    );
  }
);
