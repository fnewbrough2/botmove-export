// Reference batch runner for BOT-STEP section 1 (paste into a TS cell, or import in tests).
// Runs calls 8 at a time with Promise.allSettled, so one rejected call never loses the batch,
// and retries each rejected call once. Returns {results, failed}.
export async function runBatched(inputs, worker, { size = 8, retries = 1 } = {}) {
  const results = new Array(inputs.length);
  let pending = inputs.map((input, index) => ({ input, index, tries: 0 }));
  const failed = [];
  while (pending.length) {
    const next = [];
    for (let i = 0; i < pending.length; i += size) {
      const batch = pending.slice(i, i + size);
      const settled = await Promise.allSettled(batch.map((job) => worker(job.input)));
      settled.forEach((s, k) => {
        const job = batch[k];
        if (s.status === "fulfilled") results[job.index] = s.value;
        else if (job.tries < retries) next.push({ ...job, tries: job.tries + 1 });
        else failed.push({ index: job.index, reason: String(s.reason && s.reason.message || s.reason) });
      });
    }
    pending = next;
  }
  return { results, failed };
}
