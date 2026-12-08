import { ApiJobStatus } from "core/types";
import { JobStatusEnum } from "core/types/enums";

export async function pollJob<T extends ApiJobStatus>(
  checkJobFn: (signal?: AbortSignal) => Promise<T>,
  waitTime: number,
  limit: number | { timeoutSeconds: number } = 100,
): Promise<T> {
  let signal: AbortSignal | undefined;
  let timeout: ReturnType<typeof setTimeout> | undefined;
  if (typeof limit !== "number") {
    const controller = new AbortController();
    signal = controller.signal;
    timeout = setTimeout(() => {
      controller.abort(new Error(`Stopped waiting for the job after ${limit.timeoutSeconds} seconds.`));
    }, limit.timeoutSeconds * 1000);
  }

  try {
    for (let retries = 0; ; retries++) {
      signal?.throwIfAborted();
      const result = await checkJobFn(signal);
      if (!isJobRunning(result)) return result;
      if (typeof limit === "number" && retries >= limit) {
        throw new Error(`Polling exceeded maximum retries (${limit})`);
      }
      await wait(waitTime, signal);
    }
  } finally {
    if (timeout !== undefined) clearTimeout(timeout);
  }
}

function isJobRunning(job: ApiJobStatus): boolean {
  if (job.status === JobStatusEnum.FINISHED) return false;
  if (job.status === JobStatusEnum.FAILED) {
    throw new Error(job.error || "Job failed");
  }
  return true;
}

function wait(ms: number, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal?.throwIfAborted();
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(signal?.reason);
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}
