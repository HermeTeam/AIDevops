import { useState } from "react";

import {
  useDeleteThreadMutation,
  useThreadListQuery,
  useUpdateThreadMutation,
} from "../../api/queries";
import type { ConversationThread } from "../../api/types";
import { compactId, formatDateTime } from "../../shared/utils/format";
import { TokenBadge } from "../../shared/components/StatusBadge";
import { toneForStatus } from "../../shared/utils/severity";

export function ThreadList({
  currentThreadId,
  onResume,
}: {
  currentThreadId: string | null;
  onResume: (thread: ConversationThread) => void;
}) {
  const { data } = useThreadListQuery();
  const updateThread = useUpdateThreadMutation();
  const deleteThread = useDeleteThreadMutation();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");

  const threads = (data?.threads ?? []).filter((thread) => !thread.archived);

  return (
    <section className="panel">
      <div className="panel__header">
        <div>
          <p className="eyebrow">Recent runs</p>
          <h2>Conversation threads</h2>
        </div>
        <TokenBadge value={`${threads.length}_threads`} tone="info" />
      </div>

      {threads.length ? (
        <div className="thread-list">
          {threads.map((thread) => {
            const active = currentThreadId === thread.id;
            return (
              <article key={thread.id} className={active ? "thread-card thread-card--active" : "thread-card"}>
                <div className="thread-card__top">
                  <div>
                    {editingId === thread.id ? (
                      <div className="inline-form">
                        <input value={draftTitle} onChange={(event) => setDraftTitle(event.target.value)} />
                        <button
                          className="button button--secondary"
                          onClick={() => {
                            void updateThread.mutateAsync({ threadId: thread.id, title: draftTitle || thread.title });
                            setEditingId(null);
                          }}
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      <>
                        <strong>{thread.title}</strong>
                        <p className="subtle-copy">{compactId(thread.id)} · {formatDateTime(thread.updated_at)}</p>
                      </>
                    )}
                  </div>
                  <TokenBadge value={thread.status} tone={toneForStatus(thread.status)} />
                </div>
                <div className="thread-card__meta">
                  <span>{thread.capsule_ids.length} capsule(s)</span>
                  <span>{thread.artifact_ids.length} artifact(s)</span>
                </div>
                <div className="thread-card__actions">
                  <button className="chip-button" onClick={() => onResume(thread)}>Resume</button>
                  <button
                    className="chip-button"
                    onClick={() => {
                      setEditingId(thread.id);
                      setDraftTitle(thread.title);
                    }}
                  >
                    Rename
                  </button>
                  <button className="chip-button" onClick={() => void deleteThread.mutateAsync(thread.id)}>Archive</button>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <p className="subtle-copy">No threads yet. Start a streaming run to create one.</p>
      )}
    </section>
  );
}
