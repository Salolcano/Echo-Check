import { createAccount, createClient } from "genlayer-js";
import { studioDevnet } from "genlayer-js/chains";

const raw = process.env.GENLAYER_PRIVATE_KEY?.trim();
if (!raw) throw new Error("GENLAYER_PRIVATE_KEY is required");

export const chain = {
  ...studioDevnet,
  id: 61997,
  name: "GenLayer Studio Next",
  rpcUrls: { default: { http: ["https://studio-next.genlayer.com/api"] } },
};

export const client = createClient({
  chain,
  account: createAccount(raw.startsWith("0x") ? raw : `0x${raw}`),
});

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function finalized(hash, tries = 300) {
  for (let i = 0; i < tries; i++) {
    const tx = await client.getTransaction({ hash }).catch(() => null);
    const status = String(tx?.statusName ?? tx?.status ?? "PENDING").toUpperCase();
    if (status === "FINALIZED") return tx;
    if (["UNDETERMINED", "DECLINED", "CANCELED", "CANCELLED"].includes(status)) {
      throw new Error(`Transaction ended ${status}`);
    }
    await sleep(3000);
  }
  throw new Error("Transaction timed out");
}

export function outcome(tx) {
  return {
    execution: String(tx.txExecutionResultName ?? tx.txExecutionResult),
    consensus: String(tx.resultName ?? tx.result_name),
  };
}
