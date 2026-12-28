import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { extractErrorMessage } from "../api";
import { integrationsActions } from "../integrations";

export const integrationsKeys = {
  list: ["integrations"] as const,
  logs: ["integrations", "logs"] as const,
  vault: ["integrations", "vault"] as const,
};

export function useIntegrations() {
  return useQuery({
    queryKey: integrationsKeys.list,
    queryFn: integrationsActions.list,
  });
}

export function useIntegrationLogs() {
  return useQuery({
    queryKey: integrationsKeys.logs,
    queryFn: () => integrationsActions.getLogs(),
  });
}

export function useConnectWebhook() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ url, events, secret }: { url: string; events: string[]; secret: string }) =>
      integrationsActions.connectWebhook(url, events, secret),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.list });
      toast.success("Webhook connected");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't connect webhook");
    },
  });
}

export function useDisconnectWebhook() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: integrationsActions.disconnectWebhook,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.list });
      toast.success("Webhook disconnected");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't disconnect webhook");
    },
  });
}

export function useConnectHubspot() {
  return useMutation({
    mutationFn: integrationsActions.getHubspotAuthorizeUrl,
    onSuccess: ({ authorize_url }) => {
      window.location.href = authorize_url;
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't start HubSpot connection");
    },
  });
}

export function useDisconnectHubspot() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: integrationsActions.disconnectHubspot,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.list });
      toast.success("HubSpot disconnected");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't disconnect HubSpot");
    },
  });
}

export function useCreateApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: integrationsActions.createApiKey,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.list });
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't create the API key");
    },
  });
}

export function useRevokeApiKey() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: integrationsActions.revokeApiKey,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.list });
      toast.success("API key revoked");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Couldn't revoke the API key");
    },
  });
}

export function useVaultDocuments() {
  return useQuery({
    queryKey: integrationsKeys.vault,
    queryFn: integrationsActions.listVaultDocuments,
  });
}

export function useSyncContract() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (contractId: string) => integrationsActions.syncContract(contractId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: integrationsKeys.logs });
      toast.success("Sync triggered");
    },
    onError: (error) => {
      toast.error(extractErrorMessage(error) || "Sync failed");
    },
  });
}
