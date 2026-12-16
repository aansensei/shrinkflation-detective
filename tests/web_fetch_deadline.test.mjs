import test from "node:test";
import assert from "node:assert/strict";
import { fetchText } from "../apps/web/src/lib/fetchText.ts";

test("slow body is aborted and a later retry can succeed", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async (_url, { signal }) => ({ ok: true,
      text: () => new Promise((_resolve, reject) => {
        signal.addEventListener("abort", () => reject(new Error("aborted")), { once: true });
      }),
    });
    await assert.rejects(fetchText("/fixture.json", {}, 5), /aborted/);
    globalThis.fetch = async () => ({ ok: true, text: async () => "ready" });
    assert.equal(await fetchText("/fixture.json"), "ready");
    globalThis.fetch = async () => ({ ok: false });
    await assert.rejects(fetchText("/fixture.json"), /unavailable/);
  } finally { globalThis.fetch = original; }
});
