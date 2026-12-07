import { execFileSync } from "node:child_process";
import { createHmac } from "node:crypto";

import { E2E_DATABASE_URL } from "../playwright.config";

const repoRoot = new URL("../../..", import.meta.url).pathname;

export function agoraCli(...args: string[]): string {
  return execFileSync("uv", ["run", "agora", ...args], {
    cwd: repoRoot,
    env: { ...process.env, AGORA__DATABASE__URL: E2E_DATABASE_URL },
    encoding: "utf-8",
  });
}

function base32Decode(input: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const char of input.replace(/=+$/, "").toUpperCase()) {
    bits += alphabet.indexOf(char).toString(2).padStart(5, "0");
  }
  const bytes = bits.match(/.{8}/g) ?? [];
  return Buffer.from(bytes.map((byte) => parseInt(byte, 2)));
}

/** RFC 6238 code for `secret` at `offsetSteps` periods from now. */
export function totp(secret: string, offsetSteps = 0): string {
  const counter = Math.floor(Date.now() / 1000 / 30) + offsetSteps;
  const message = Buffer.alloc(8);
  message.writeBigUInt64BE(BigInt(counter));
  const digest = createHmac("sha1", base32Decode(secret)).update(message).digest();
  const offset = (digest[digest.length - 1] ?? 0) & 0x0f;
  const code = (digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return code.toString().padStart(6, "0");
}
