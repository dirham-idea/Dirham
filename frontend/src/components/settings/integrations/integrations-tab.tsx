import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { toast } from "sonner";
import {
  ArrowCounterClockwiseIcon,
  CircleNotchIcon,
  KeyIcon,
  LinkSimpleIcon,
  PlugsConnectedIcon,
  WebhooksLogoIcon,
} from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { organizationsActions } from "@/actions/organizations";
import { WEBHOOK_EVENTS, integrationsActions, type Integration } from "@/actions/integrations";
import {
  useConnectHubspot,
  useConnectWebhook,
  useCreateApiKey,
  useDisconnectHubspot,
  useDisconnectWebhook,
  useIntegrationLogs,
  useIntegrations,
  useRevokeApiKey,
  useVaultDocuments,
} from "@/actions/hooks/use-integrations";

const EVENT_LABELS: Record<string, string> = {
  "contract.approved": "Contract approved",
  "compliance.completed": "Compliance check completed",
};

const STATUS_STYLES: Record<string, string> = {
  connected: "bg-green-500/10 text-green-700",
  disconnected: "bg-muted text-muted-foreground",
  error: "bg-destructive/10 text-destructive",
};

const LOG_STATUS_STYLES: Record<string, string> = {
  success: "bg-green-500/10 text-green-700",
  retrying: "bg-amber-500/10 text-amber-700",
  failed: "bg-destructive/10 text-destructive",
};

function StatusPill({ status }: { status: string }) {
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_STYLES[status] || STATUS_STYLES.disconnected}`}>
      {status}
    </span>
  );
}

function WebhookCard({ integration, isAdmin }: { integration?: Integration; isAdmin: boolean }) {
  const connected = integration?.status === "connected" || integration?.status === "error";
  const [url, setUrl] = useState("");
  const [secret, setSecret] = useState("");
  const [events, setEvents] = useState<string[]>([...WEBHOOK_EVENTS]);
  const connect = useConnectWebhook();
  const disconnect = useDisconnectWebhook();

  const toggleEvent = (event: string) => {
    setEvents((prev) => (prev.includes(event) ? prev.filter((e) => e !== event) : [...prev, event]));
  };

  return (
    <div className="p-5 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <WebhooksLogoIcon className="size-5 text-primary" />
          <h4 className="font-semibold">Generic Webhook</h4>
        </div>
        {integration && <StatusPill status={integration.status} />}
      </div>

      {connected ? (
        <div className="space-y-3">
          <div>
            <Label className="text-xs text-muted-foreground">Endpoint</Label>
            <p className="text-sm font-mono truncate">{integration!.config.url}</p>
          </div>
          <div>
            <Label className="text-xs text-muted-foreground">Subscribed events</Label>
            <p className="text-sm">{(integration!.config.events || []).join(", ") || "None"}</p>
          </div>
          {integration!.last_synced_at && (
            <p className="text-xs text-muted-foreground">
              Last delivery: {format(new Date(integration!.last_synced_at), "MMM d, h:mm a")}
            </p>
          )}
          {integration!.error && (
            <p className="text-xs text-destructive">{integration!.error}</p>
          )}
          {isAdmin && (
            <Button
              variant="outline"
              size="sm"
              disabled={disconnect.isPending}
              onClick={() => disconnect.mutate()}
            >
              Disconnect
            </Button>
          )}
        </div>
      ) : isAdmin ? (
        <div className="space-y-3">
          <div>
            <Label className="mb-1 block">Endpoint URL</Label>
            <Input
              placeholder="https://your-app.example.com/webhooks/derham"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </div>
          <div>
            <Label className="mb-1 block">Signing secret</Label>
            <Input
              type="password"
              placeholder="Shared secret to verify X-Derham-Signature"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label className="block">Events</Label>
            {WEBHOOK_EVENTS.map((event) => (
              <label key={event} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={events.includes(event)}
                  onCheckedChange={() => toggleEvent(event)}
                />
                {EVENT_LABELS[event] || event}
              </label>
            ))}
          </div>
          <Button
            disabled={!url || !secret || events.length === 0 || connect.isPending}
            onClick={() => connect.mutate({ url, events, secret })}
          >
            {connect.isPending ? "Connecting…" : "Connect webhook"}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">Not connected — Admin role required to connect.</p>
      )}
    </div>
  );
}

function HubspotCard({ integration, isAdmin }: { integration?: Integration; isAdmin: boolean }) {
  const connected = integration?.status === "connected" || integration?.status === "error";
  const connect = useConnectHubspot();
  const disconnect = useDisconnectHubspot();

  return (
    <div className="p-5 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <PlugsConnectedIcon className="size-5 text-primary" />
          <h4 className="font-semibold">HubSpot</h4>
        </div>
        {integration && <StatusPill status={integration.status} />}
      </div>

      {connected ? (
        <div className="space-y-3">
          {integration!.last_synced_at && (
            <p className="text-xs text-muted-foreground">
              Last sync: {format(new Date(integration!.last_synced_at), "MMM d, h:mm a")}
            </p>
          )}
          {integration!.error && <p className="text-xs text-destructive">{integration!.error}</p>}
          {isAdmin && (
            <Button variant="outline" size="sm" disabled={disconnect.isPending} onClick={() => disconnect.mutate()}>
              Disconnect
            </Button>
          )}
        </div>
      ) : (
        <div className="space-y-2">
          <p className="text-sm text-muted-foreground">
            Push approved contracts and compliance summaries as HubSpot deals.
          </p>
          <Button
            disabled={!isAdmin || connect.isPending}
            title={!isAdmin ? "Admin role required" : undefined}
            onClick={() => connect.mutate()}
          >
            <LinkSimpleIcon className="size-4" />
            {connect.isPending ? "Redirecting…" : "Connect HubSpot"}
          </Button>
        </div>
      )}
    </div>
  );
}

function ApiKeyCard({ integration, isAdmin }: { integration?: Integration; isAdmin: boolean }) {
  const connected = integration?.status === "connected";
  const create = useCreateApiKey();
  const revoke = useRevokeApiKey();
  const newKey = connected ? create.data?.api_key : undefined;

  const createKey = () => {
    if (connected && !window.confirm("Replace the current key? The application using it stops working until you give it the new one.")) return;
    create.mutate();
  };

  return (
    <div className="p-5 border rounded-xl shadow-island bg-card">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <KeyIcon className="size-5 text-primary" />
          <h4 className="font-semibold">Vault API</h4>
        </div>
        {integration && <StatusPill status={integration.status} />}
      </div>
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Let another application deposit finished PDFs here and read them back.
        </p>
        {newKey ? (
          <div className="space-y-1.5">
            <Label htmlFor="vault-api-key">Copy this key now, it won't be shown again</Label>
            <div className="flex gap-2">
              <Input id="vault-api-key" readOnly value={newKey} className="font-mono" onFocus={(e) => e.target.select()} />
              <Button
                variant="outline"
                onClick={() =>
                  navigator.clipboard.writeText(newKey).then(
                    () => toast.success("Key copied"),
                    () => toast.error("Couldn't copy, select the key and copy it yourself"),
                  )
                }
              >
                Copy
              </Button>
            </div>
          </div>
        ) : (
          connected && <p className="text-sm font-mono">drh_…{integration.config.hint}</p>
        )}
        {isAdmin ? (
          <div className="flex gap-2">
            <Button size="sm" variant={connected ? "outline" : "default"} disabled={create.isPending} onClick={createKey}>
              {create.isPending ? "Creating…" : connected ? "Replace key" : "Create API key"}
            </Button>
            {connected && (
              <Button size="sm" variant="outline" disabled={revoke.isPending} onClick={() => revoke.mutate()}>
                Revoke
              </Button>
            )}
          </div>
        ) : (
          !connected && <p className="text-sm text-muted-foreground">Admin role required to create a key.</p>
        )}
      </div>
    </div>
  );
}

function VaultTable() {
  const { data: documents, isLoading, error, refetch } = useVaultDocuments();

  const download = async (reference: string) => {
    try {
      const url = URL.createObjectURL(await integrationsActions.getVaultDocumentFile(reference));
      const link = document.createElement("a");
      link.href = url;
      link.download = `${reference}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Couldn't download this document");
    }
  };

  if (isLoading) return <div className="h-10 bg-muted rounded-lg animate-pulse" />;

  if (error) {
    return (
      <div className="text-center py-6">
        <p className="text-sm text-muted-foreground mb-3">Couldn't load the deposited documents.</p>
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          <ArrowCounterClockwiseIcon className="size-4" />
          Retry
        </Button>
      </div>
    );
  }

  if (!documents?.length) {
    return <p className="text-sm text-muted-foreground py-4">No documents deposited yet.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-muted/60">
            <th className="p-3 text-left font-semibold">Document</th>
            <th className="p-3 text-left font-semibold">Their reference</th>
            <th className="p-3 text-left font-semibold">SHA-256</th>
            <th className="p-3 text-left font-semibold">Deposited</th>
            <th className="p-3" />
          </tr>
        </thead>
        <tbody>
          {documents.map((d) => (
            <tr key={d.reference} className="border-t border-border/50">
              <td className="p-3">{d.title}</td>
              <td className="p-3 font-mono text-xs">{d.external_ref}</td>
              <td className="p-3 font-mono text-xs text-muted-foreground" title={d.sha256}>{d.sha256.slice(0, 16)}…</td>
              <td className="p-3 text-muted-foreground text-xs">{format(new Date(d.archived_at), "MMM d, h:mm a")}</td>
              <td className="p-3 text-right">
                <Button variant="outline" size="sm" aria-label={`Download ${d.title}`} onClick={() => download(d.reference)}>
                  Download
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SyncLogTable() {
  const { data: logs, isLoading, error, refetch } = useIntegrationLogs();

  if (isLoading) {
    return (
      <div className="space-y-2">
        {[0, 1, 2].map((i) => (
          <div key={i} className="h-10 bg-muted rounded-lg animate-pulse" />
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className="text-center py-6">
        <p className="text-sm text-muted-foreground mb-3">Couldn't load the delivery log.</p>
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          <ArrowCounterClockwiseIcon className="size-4" />
          Retry
        </Button>
      </div>
    );
  }

  if (!logs?.length) {
    return <p className="text-sm text-muted-foreground py-4">No delivery attempts yet.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="bg-muted/60">
            <th className="p-3 text-left font-semibold">Provider</th>
            <th className="p-3 text-left font-semibold">Event</th>
            <th className="p-3 text-left font-semibold">Status</th>
            <th className="p-3 text-left font-semibold">Attempt</th>
            <th className="p-3 text-left font-semibold">When</th>
          </tr>
        </thead>
        <tbody>
          {logs.map((entry) => (
            <tr key={entry.id} className="border-t border-border/50">
              <td className="p-3 capitalize">{entry.provider}</td>
              <td className="p-3">{entry.event_type}</td>
              <td className="p-3">
                <span className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium ${LOG_STATUS_STYLES[entry.status]}`}>
                  {entry.status}
                </span>
              </td>
              <td className="p-3 text-muted-foreground">{entry.attempt}</td>
              <td className="p-3 text-muted-foreground text-xs">
                {format(new Date(entry.created_at), "MMM d, h:mm a")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function IntegrationsTab() {
  const { data: org } = useQuery({
    queryKey: ["org", "me"],
    queryFn: organizationsActions.getMyOrg,
  });
  const isAdmin = org?.role === "admin";
  const { data: integrations, isLoading, error, refetch } = useIntegrations();

  const webhookIntegration = integrations?.find((i) => i.provider === "webhook");
  const hubspotIntegration = integrations?.find((i) => i.provider === "hubspot");
  const apiIntegration = integrations?.find((i) => i.provider === "api");

  return (
    <div className="space-y-6">
      {isLoading && (
        <div className="flex items-center justify-center py-8">
          <CircleNotchIcon className="size-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {!isLoading && error && (
        <div className="text-center py-8">
          <p className="text-sm text-muted-foreground mb-3">Couldn't load integrations.</p>
          <Button variant="outline" onClick={() => refetch()}>
            <ArrowCounterClockwiseIcon className="size-4" />
            Retry
          </Button>
        </div>
      )}

      {!isLoading && !error && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <WebhookCard integration={webhookIntegration} isAdmin={isAdmin} />
            <HubspotCard integration={hubspotIntegration} isAdmin={isAdmin} />
            <ApiKeyCard integration={apiIntegration} isAdmin={isAdmin} />
          </div>

          {isAdmin && (
            <div className="p-5 border rounded-xl shadow-island bg-card">
              <h4 className="font-semibold mb-4">Deposited documents</h4>
              <VaultTable />
            </div>
          )}

          <div className="p-5 border rounded-xl shadow-island bg-card">
            <h4 className="font-semibold mb-4">Delivery log</h4>
            <SyncLogTable />
          </div>
        </>
      )}
    </div>
  );
}
