import { build } from "esbuild";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { join, resolve } from "node:path";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const outdir = mkdtempSync(join(tmpdir(), "forge-tests-"));
const entries = [
  "agentStatus.test.mts",
  "jiraMapping.test.mts",
  "jiraResolver.test.mts",
  "nexusClient.test.mts",
].map((file) => join(root, "tests", file));

await build({
  entryPoints: entries,
  bundle: true,
  platform: "node",
  format: "esm",
  outdir,
  outExtension: { ".js": ".mjs" },
  logLevel: "warning",
});

const outputs = readdirSync(outdir)
  .filter((file) => file.endsWith(".mjs"))
  .map((file) => join(outdir, file));

execFileSync(process.execPath, ["--test", ...outputs], { stdio: "inherit" });