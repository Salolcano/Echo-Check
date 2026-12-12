import { readFileSync, writeFileSync } from "node:fs";
import { client, finalized, outcome } from "./common.mjs";

const file = new URL("../deployment.json", import.meta.url);
const record = JSON.parse(readFileSync(file, "utf8"));
const address = process.env.CONTRACT_ADDRESS?.trim() || record.contractAddress;
if (!address) throw new Error("Deploy first (npm run deploy) or set CONTRACT_ADDRESS");

// The four demo files must be served from four different domains.
const repo = process.env.DEMO_REPO?.trim(); // e.g. "yourname/echo-check"
if (!repo) throw new Error("DEMO_REPO is required, e.g. yourname/echo-check (public repo, branch main)");
const sources = [
  `https://raw.githubusercontent.com/${repo}/main/demo/official-report.txt`,
  `https://cdn.jsdelivr.net/gh/${repo}@main/demo/wire-copy.txt`,
  `https://cdn.statically.io/gh/${repo}/main/demo/paraphrase-blog.txt`,
  `https://raw.githack.com/${repo}/main/demo/independent-survey.txt`,
];
const id = `marlow-${Date.now().toString(36)}`;

async function write(label, functionName, args, intelligent = false) {
  const fees = await client.estimateTransactionFees({
    leaderTimeunitsAllocation: intelligent ? 700n : 180n,
    validatorTimeunitsAllocation: intelligent ? 900n : 360n,
  });
  const hash = await client.writeContract({ address, functionName, args, fees });
  console.log(`${label}_TX=${hash}`);
  const tx = await finalized(hash);
  const { execution, consensus } = outcome(tx);
  if (execution !== "FINISHED_WITH_RETURN" || consensus === "MAJORITY_DISAGREE") {
    throw new Error(`${label} failed: ${execution} / ${consensus}`);
  }
  return hash;
}

const openTx = await write("OPEN", "open_set", [
  id,
  "Did the Marlow bridge close for structural repairs in March?",
  sources,
  3,
]);
const checkTx = await write("CHECK", "check_set", [id], true);

const view = await client.readContract({ address, functionName: "get_independence", args: [id], jsonSafeReturn: true });
const item = await client.readContract({ address, functionName: "get_set", args: [id], jsonSafeReturn: true });
const edges = item.attempts?.[0]?.edges ?? [];
console.log(JSON.stringify({ id, view, edges: edges.map((e) => `${e.derived}->${e.origin} ${e.basis}`) }, null, 2));

// Four sources, but sources 0 and 1 share wording and source 2 credits source 0: two origins, three required.
const ok =
  view.sealed === true &&
  view.passes === false &&
  view.classification === "INSUFFICIENT_ROOTS" &&
  view.roots_max === 2 &&
  edges.some((e) => e.basis === "COPY");
if (!ok) throw new Error("Live result differs from the expected demo outcome");

record.liveValidation = {
  setId: id,
  openTransaction: openTx,
  checkTransaction: checkTx,
  classification: view.classification,
  rootsMin: view.roots_min,
  rootsMax: view.roots_max,
  origins: view.origins,
  receipt: view.receipt,
};
writeFileSync(file, JSON.stringify(record, null, 2) + "\n");
