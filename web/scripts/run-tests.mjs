import { spawnSync } from "node:child_process";

const result = spawnSync(process.execPath, ["node_modules/vitest/vitest.mjs", "run", "--reporter=dot"], {
  encoding: "utf8",
  stdio: ["inherit", "pipe", "pipe"],
});
const output = `${result.stdout ?? ""}${result.stderr ?? ""}`;
const match = output.match(/^\s*Tests\s+(\d+) passed\b/m);
if (match) process.stdout.write(`${match[1]} passed (Vitest unit tests)\n`);
process.stdout.write(output);
if (result.error) {
  process.stderr.write(`${result.error.message}\n`);
  process.exitCode = 1;
} else {
  process.exitCode = result.status ?? 1;
}
