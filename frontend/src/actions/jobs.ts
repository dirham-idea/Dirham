import { api } from "./api";

export type JobStatus = "pending" | "running" | "completed" | "failed";

export interface JobUpdate<TResult = unknown> {
  job_id: string;
  status: JobStatus;
  progress: number;
  stage_message: string | null;
  result: TResult | null;
  error: string | null;
}

export const jobsActions = {
  /**
   * Consumes the backend's SSE job stream (GET /jobs/{id}/stream), yielding
   * each status update as it arrives. Uses fetch + a manual ReadableStream
   * reader rather than the browser's EventSource — same pattern already
   * used for streaming AI suggestions — so it goes through the shared
   * credentials:"include" cookie auth instead of EventSource's separate
   * (and more limited) withCredentials handling.
   */
  async *streamJob<TResult = unknown>(
    jobId: string
  ): AsyncGenerator<JobUpdate<TResult>> {
    const response = await fetch(`${api.baseUrl}/jobs/${jobId}/stream`, {
      credentials: "include",
    });

    if (!response.ok || !response.body) {
      throw new Error(`Streaming job ${jobId} failed (${response.status})`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    const parseEvent = (block: string): JobUpdate<TResult> | null => {
      const dataLines = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim());
      if (!dataLines.length) return null;
      try {
        return JSON.parse(dataLines.join("")) as JobUpdate<TResult>;
      } catch {
        return null;
      }
    };

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      // SSE events are separated by a blank line.
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";

      for (const block of events) {
        const update = parseEvent(block);
        if (update) yield update;
      }
    }

    const tail = parseEvent(buffer);
    if (tail) yield tail;
  },

  /**
   * Kicks off a job (POST returns {job_id} immediately) and drives it to
   * completion, calling onUpdate for every progress event along the way.
   * Resolves with the final result, or throws with the job's error message
   * if it failed. onJobId fires right after enqueue (before the job has
   * necessarily done any work) so a caller can persist the id — e.g. to
   * resume watching it if the user navigates away before it finishes.
   */
  async runJob<TResult = unknown>(
    endpoint: string,
    onUpdate?: (update: JobUpdate<TResult>) => void,
    onJobId?: (jobId: string) => void
  ): Promise<TResult> {
    const { job_id } = await api.post<{ job_id: string }>(endpoint);
    onJobId?.(job_id);

    let final: JobUpdate<TResult> | null = null;
    for await (const update of this.streamJob<TResult>(job_id)) {
      onUpdate?.(update);
      if (update.status === "completed" || update.status === "failed") {
        final = update;
      }
    }

    if (!final || final.status === "failed") {
      throw new Error(final?.error || "Job failed");
    }
    return final.result as TResult;
  },

  /**
   * Reconnects to a job that's already running (or already finished) —
   * used when the user navigates back to a page mid-pipeline. No POST is
   * made; this just watches the existing job_id to completion. If the job
   * finished while the user was away, the stream reports its final state
   * immediately on the first event.
   */
  async resumeJob<TResult = unknown>(
    jobId: string,
    onUpdate?: (update: JobUpdate<TResult>) => void
  ): Promise<TResult> {
    let final: JobUpdate<TResult> | null = null;
    for await (const update of this.streamJob<TResult>(jobId)) {
      onUpdate?.(update);
      if (update.status === "completed" || update.status === "failed") {
        final = update;
      }
    }

    if (!final || final.status === "failed") {
      throw new Error(final?.error || "Job failed");
    }
    return final.result as TResult;
  },
};
