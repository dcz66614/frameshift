// T003 Oracle CLI runner (node, offline, no network, no media access).
// Usage:
//   node dist/cli.js --fixture <path/to/FS-001.json>   -> analysis JSON on stdout
//   node dist/cli.js --all <tests/fixtures dir>       -> {"fixtures": {id: analysis}}
// The fixture file's frozen "expected"/"notes" fields are stripped before
// analysis; the CLI prints only what the Oracle itself computed.
import * as fs from "node:fs";
import * as path from "node:path";
import { analyzeEditList } from "./timecodeOracle.js";
import type { EditListInput } from "./timecodeOracle.js";

function analyseFile(file: string): unknown {
  const raw = JSON.parse(fs.readFileSync(file, "utf-8")) as Record<string, unknown> & EditListInput;
  const { expected: _expected, notes: _notes, ...input } = raw;
  void _expected;
  void _notes;
  return analyzeEditList(input as EditListInput);
}

function main(argv: string[]): number {
  if (argv[0] === "--fixture" && argv[1]) {
    process.stdout.write(JSON.stringify(analyseFile(argv[1])) + "\n");
    return 0;
  }
  if (argv[0] === "--all" && argv[1]) {
    const dir = argv[1];
    const files = fs
      .readdirSync(dir)
      .filter((f) => /^FS-\d{3}\.json$/.test(f))
      .sort();
    const out: Record<string, unknown> = {};
    for (const f of files) {
      const id = path.basename(f, ".json");
      out[id] = analyseFile(path.join(dir, f));
    }
    process.stdout.write(JSON.stringify({ fixtures: out }) + "\n");
    return 0;
  }
  process.stderr.write("usage: cli.js --fixture <file> | --all <fixtures-dir>\n");
  return 2;
}

process.exitCode = main(process.argv.slice(2));
