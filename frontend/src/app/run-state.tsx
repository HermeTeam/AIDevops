import { createContext, useContext, useMemo, useState } from "react";

import type {
  ApprovalRequest,
  ArtifactBundle,
  CloudAccount,
  ConversationMessage,
  ConversationThread,
  ToolCapsule,
  ToolOutput,
} from "../api/types";

interface ToolCallRecord {
  toolName: string;
  result: ToolOutput;
}

interface RunState {
  cloudAccount: CloudAccount | null;
  capsule: ToolCapsule | null;
  artifact: ArtifactBundle | null;
  currentThread: ConversationThread | null;
  threadMessages: ConversationMessage[];
  approvals: ApprovalRequest[];
  toolCalls: ToolCallRecord[];
  setCloudAccount: (cloudAccount: CloudAccount) => void;
  setRunResult: (capsule: ToolCapsule, artifact: ArtifactBundle) => void;
  setCurrentThread: (thread: ConversationThread | null) => void;
  setThreadMessages: (messages: ConversationMessage[]) => void;
  addToolCall: (toolName: string, result: ToolOutput) => void;
  addApproval: (approval: ApprovalRequest) => void;
}

const RunStateContext = createContext<RunState | null>(null);

export function RunStateProvider({ children }: { children: React.ReactNode }) {
  const [cloudAccount, setCloudAccount] = useState<CloudAccount | null>(null);
  const [capsule, setCapsule] = useState<ToolCapsule | null>(null);
  const [artifact, setArtifact] = useState<ArtifactBundle | null>(null);
  const [currentThread, setCurrentThread] = useState<ConversationThread | null>(null);
  const [threadMessages, setThreadMessages] = useState<ConversationMessage[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [toolCalls, setToolCalls] = useState<ToolCallRecord[]>([]);

  const value = useMemo<RunState>(
    () => ({
      cloudAccount,
      capsule,
      artifact,
      currentThread,
      threadMessages,
      approvals,
      toolCalls,
      setCloudAccount,
      setCurrentThread,
      setThreadMessages,
      setRunResult(nextCapsule, nextArtifact) {
        setCapsule(nextCapsule);
        setArtifact(nextArtifact);
        setToolCalls([]);
      },
      addToolCall(toolName, result) {
        setToolCalls((current) => [{ toolName, result }, ...current]);
      },
      addApproval(approval) {
        setApprovals((current) => [approval, ...current]);
      },
    }),
    [approvals, artifact, capsule, cloudAccount, currentThread, threadMessages, toolCalls],
  );

  return <RunStateContext.Provider value={value}>{children}</RunStateContext.Provider>;
}

export function useRunState() {
  const context = useContext(RunStateContext);
  if (!context) throw new Error("useRunState must be used within RunStateProvider");
  return context;
}
