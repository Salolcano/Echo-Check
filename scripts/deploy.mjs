import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { client, finalized, outcome } from "./common.mjs";

const code = new Uint8Array(readFileSync(new URL("../contracts/echo_check.py", import.meta.url)));
const fees = await client.estimateTransactionFees({
  leaderTimeunitsAllocation: 400n,
  validatorTimeunitsAllocation: 600n,
});
const hash = await client.deployContract({ code, args: [], fees });
console.log(`DEPLOY_TX=${hash}`);

const tx = await finalized(hash, 240);
const { execution, consensus } = outcome(tx);
if (execution !== "FINISHED_WITH_RETURN" || consensus === "MAJORITY_DISAGREE") {
  throw new Error(`Deployment failed: ${execution} / ${consensus}`);
}
const address = tx?.data?.contract_address ?? tx?.txDataDecoded?.contractAddress;
if (!address) throw new Error("Missing contract address");
console.log(`CONTRACT_ADDRESS=${address}\nEXECUTION=${execution}\nCONSENSUS=${consensus}`);

const file = new URL("../deployment.json", import.meta.url);
const record = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
Object.assign(record, {
  contractAddress: address,
  deploymentTransaction: hash,
  deployedAt: new Date().toISOString().slice(0, 10),
  execution,
  consensus,
  liveValidation: null,
});
writeFileSync(file, JSON.stringify(record, null, 2) + "\n");
