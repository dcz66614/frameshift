// FrameShift (P017) — T003 independent Reference Oracle.
// BigInt rational arithmetic. Implemented from PROJECT_BOOK §4–§7 only;
// it never imports Python code and never calls the Python engine.

function bigintGcd(a: bigint, b: bigint): bigint {
  let x = a < 0n ? -a : a;
  let y = b < 0n ? -b : b;
  while (y !== 0n) {
    const t = x % y;
    x = y;
    y = t;
  }
  return x === 0n ? 1n : x;
}

/** Exact rational number, always stored in normalised form (den > 0, gcd = 1). */
export class Rational {
  readonly n: bigint;
  readonly d: bigint;

  constructor(n: bigint, d: bigint = 1n) {
    if (d === 0n) throw new Error("Rational: zero denominator");
    let num = n;
    let den = d;
    if (den < 0n) {
      num = -num;
      den = -den;
    }
    const g = bigintGcd(num, den);
    this.n = num / g;
    this.d = den / g;
  }

  static fromInt(v: number | bigint): Rational {
    return new Rational(BigInt(v), 1n);
  }

  static parse(text: string): Rational {
    const parts = text.split("/");
    if (parts.length === 1) return new Rational(BigInt(parts[0]), 1n);
    if (parts.length === 2) return new Rational(BigInt(parts[0]), BigInt(parts[1]));
    throw new Error(`Rational.parse: bad fraction string ${text}`);
  }

  add(o: Rational): Rational {
    return new Rational(this.n * o.d + o.n * this.d, this.d * o.d);
  }

  sub(o: Rational): Rational {
    return new Rational(this.n * o.d - o.n * this.d, this.d * o.d);
  }

  mul(o: Rational): Rational {
    return new Rational(this.n * o.n, this.d * o.d);
  }

  div(o: Rational): Rational {
    if (o.n === 0n) throw new Error("Rational: division by zero");
    return new Rational(this.n * o.d, this.d * o.n);
  }

  neg(): Rational {
    return new Rational(-this.n, this.d);
  }

  abs(): Rational {
    return new Rational(this.n < 0n ? -this.n : this.n, this.d);
  }

  /** -1, 0, 1 */
  cmp(o: Rational): number {
    const l = this.n * o.d;
    const r = o.n * this.d;
    if (l < r) return -1;
    if (l > r) return 1;
    return 0;
  }

  equals(o: Rational): boolean {
    return this.cmp(o) === 0;
  }

  isInteger(): boolean {
    return this.d === 1n;
  }

  /** Floor towards -infinity, as a bigint. All values here are >= 0. */
  floor(): bigint {
    if (this.n >= 0n) return this.n / this.d;
    return -((-this.n + this.d - 1n) / this.d);
  }

  toNumber(): number {
    return Number(this.n) / Number(this.d);
  }

  /** Canonical serialisation: always "numerator/denominator", e.g. "86400/1". */
  toString(): string {
    return `${this.n.toString()}/${this.d.toString()}`;
  }
}

/** Canonical JSON: UTF-8, stable key order, no insignificant whitespace. */
export function canonicalJson(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value) ?? "null";
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(obj[k])}`).join(",")}}`;
}
