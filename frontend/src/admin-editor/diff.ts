/** What is different between two texts, word by word. */
export interface Piece { text: string; kind: "same" | "gone" | "new" }

export function compare(before: string, after: string): Piece[] {
  const one = before.match(/\s+|[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu) ?? [];
  const other = after.match(/\s+|[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu) ?? [];
  const width = other.length + 1;
  const common = new Uint16Array((one.length + 1) * width);
  for (let row = one.length - 1; row >= 0; row -= 1) {
    for (let column = other.length - 1; column >= 0; column -= 1) {
      common[row * width + column] = one[row] === other[column]
        ? common[(row + 1) * width + column + 1] + 1 : Math.max(common[(row + 1) * width + column], common[row * width + column + 1]);
    }
  }
  const found: Piece[] = [];
  const add = (text: string, kind: Piece["kind"]) => {
    const last = found[found.length - 1];
    if (last?.kind === kind) last.text += text; else found.push({ text, kind });
  };
  let row = 0;
  let column = 0;
  while (row < one.length || column < other.length) {
    if (row < one.length && column < other.length && one[row] === other[column]) { add(one[row], "same"); row += 1; column += 1; }
    else if (row < one.length && (column >= other.length || common[(row + 1) * width + column] >= common[row * width + column + 1])) { add(one[row], "gone"); row += 1; }
    else { add(other[column], "new"); column += 1; }
  }
  return found;
}
