/**
 * Deterministic azulejo tiles: the same id always yields the same pattern.
 * Colours are CSS variables, so a pattern follows whichever theme is active.
 */

export interface Tile {
  x: number;
  y: number;
  path: string;
  rotation: number;
  background: string;
  foreground: string;
}

// Motifs drawn in a 10x10 cell. Humans get curves, agents get angles.
const HUMAN_MOTIFS = [
  "M0 0 A10 10 0 0 1 10 10 L0 10 Z", // quarter disc
  "M0 0 H10 A5 5 0 0 1 0 0 Z", // half moon
  "M5 1.5 A3.5 3.5 0 1 1 4.99 1.5 Z", // dot
  "M0 10 A10 10 0 0 1 10 0 V10 Z", // inverse quarter
  "M0 5 A5 5 0 0 1 10 5 A5 5 0 0 1 0 5 Z", // lens
];
const AGENT_MOTIFS = [
  "M0 0 L10 0 L0 10 Z", // half triangle
  "M0 0 L10 5 L0 10 Z", // arrow
  "M0 0 H4 V10 H0 Z M6 0 H8 V10 H6 Z", // bars
  "M0 10 L5 0 L10 10 Z", // peak
  "M2 2 H8 V8 H2 Z", // inset square
];

const HUMAN_COLORS = ["var(--t-accent)", "var(--t-accent)", "var(--t-money)", "var(--t-text)"];
const AGENT_COLORS = ["var(--t-agent)", "var(--t-text)"];

function hash(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

function random(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function tilePattern(
  id: string,
  kind: "human" | "agent",
  cols: number,
  rows: number = cols,
): Tile[] {
  const next = random(hash(id));
  const motifs = kind === "agent" ? AGENT_MOTIFS : HUMAN_MOTIFS;
  const colors = kind === "agent" ? AGENT_COLORS : HUMAN_COLORS;
  const pick = <T>(list: readonly T[]): T => list[Math.floor(next() * list.length)] as T;
  const primary = pick(colors);
  const motif = pick(motifs);
  const accentMotif = pick(motifs);
  const tiles: Tile[] = [];
  // Azulejo panels repeat one motif with rotations; one cell breaks the rhythm.
  const odd = Math.floor(next() * cols * rows);
  for (let y = 0; y < rows; y += 1) {
    for (let x = 0; x < cols; x += 1) {
      const index = y * cols + x;
      const inverted = (x + y) % 2 === 1;
      tiles.push({
        x,
        y,
        path: index === odd ? accentMotif : motif,
        rotation: ((x * 2 + y + Math.floor(next() * 2)) % 4) * 90,
        background: inverted ? "var(--t-surface)" : primary,
        foreground: inverted ? primary : "var(--t-surface)",
      });
    }
  }
  return tiles;
}
