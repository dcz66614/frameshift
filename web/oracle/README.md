# web/oracle — independent TypeScript BigInt Reference Oracle

Owner: T003, in a FRESH session that must NOT be given the Python
implementation code (IMPLEMENTATION_PLAN §8.1). Files:

- `rational.ts` — BigInt rational arithmetic
- `timecodeOracle.ts` — independent timecode/reference algorithm
- `fixturesOracle.test.ts` — Vitest对照 tests against tests/fixtures/

The Oracle shares only the input fixtures and the frozen mathematical
contract with the Python core. It never imports Python code and never
calls the Python engine. `npm run test:oracle` is added by T003.
