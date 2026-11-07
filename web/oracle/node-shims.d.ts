// Minimal local type shims for the Oracle CLI runner (web/oracle/cli.ts).
// @types/node IS installed (24.19.2, T012; see web/package-lock.json),
// but these narrow declarations are kept as-is: they predate the install,
// the tsc build passes with them, and removing them is out of scope.
// No new dependency is introduced by keeping them.
// The Oracle algorithm files (rational.ts, timecodeOracle.ts) need no
// Node types at all; only the CLI runner does.
declare module "node:fs" {
  export function readFileSync(path: string, encoding: "utf-8"): string;
  export function readdirSync(path: string): string[];
}
declare module "node:path" {
  export function join(...parts: string[]): string;
  export function basename(p: string, ext?: string): string;
}
declare const process: {
  argv: string[];
  stdout: { write(s: string): void };
  stderr: { write(s: string): void };
  exitCode: number;
};
