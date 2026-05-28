import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { smartMcpApi } from "./client";

export const queryKeys = {
  health: ["health"] as const,
  billing: ["billing"] as const,
  audit: ["audit"] as const,
  threads: ["threads"] as const,
  thread: (threadId: string | null) => ["thread", threadId] as const,
  tools: (capsuleId: string | null) => ["tools", capsuleId] as const,
  capsule: (capsuleId: string | null) => ["capsule", capsuleId] as const,
  artifact: (artifactId: string | null) => ["artifact", artifactId] as const,
};

export function useHealthQuery() {
  return useQuery({ queryKey: queryKeys.health, queryFn: smartMcpApi.health });
}

export function useBillingQuery() {
  return useQuery({ queryKey: queryKeys.billing, queryFn: smartMcpApi.getBillingSummary });
}

export function useAuditQuery() {
  return useQuery({ queryKey: queryKeys.audit, queryFn: smartMcpApi.listAuditEvents });
}

export function useCapsuleToolsQuery(capsuleId: string | null) {
  return useQuery({
    queryKey: queryKeys.tools(capsuleId),
    queryFn: () => smartMcpApi.listCapsuleTools(capsuleId!),
    enabled: Boolean(capsuleId),
  });
}

export function useCapsuleQuery(capsuleId: string | null) {
  return useQuery({
    queryKey: queryKeys.capsule(capsuleId),
    queryFn: () => smartMcpApi.getCapsule(capsuleId!),
    enabled: Boolean(capsuleId),
  });
}

export function useArtifactQuery(artifactId: string | null) {
  return useQuery({
    queryKey: queryKeys.artifact(artifactId),
    queryFn: () => smartMcpApi.getArtifact(artifactId!),
    enabled: Boolean(artifactId),
  });
}

export function useConnectAwsAccountMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: smartMcpApi.connectAwsAccount,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.audit }),
  });
}

export function useCreatePlanMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: smartMcpApi.createPlan,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.audit });
      queryClient.invalidateQueries({ queryKey: queryKeys.billing });
    },
  });
}

export function useToolCallMutation(capsuleId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { tool_name: string; arguments?: Record<string, unknown> }) =>
      smartMcpApi.callTool(capsuleId!, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.audit }),
  });
}

export function useCreateApprovalMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: smartMcpApi.createApproval,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.audit }),
  });
}

export function useThreadListQuery() {
  return useQuery({ queryKey: queryKeys.threads, queryFn: smartMcpApi.listThreads });
}

export function useThreadDetailQuery(threadId: string | null) {
  return useQuery({
    queryKey: queryKeys.thread(threadId),
    queryFn: () => smartMcpApi.getThread(threadId!),
    enabled: Boolean(threadId),
  });
}

export function useUpdateThreadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ threadId, title }: { threadId: string; title: string }) =>
      smartMcpApi.updateThread(threadId, { title }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.threads }),
  });
}

export function useDeleteThreadMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (threadId: string) => smartMcpApi.deleteThread(threadId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.threads }),
  });
}
