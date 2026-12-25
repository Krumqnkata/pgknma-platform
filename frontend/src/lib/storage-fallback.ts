/**
 * With storage switched off (strict privacy settings) even reading `localStorage` throws, and the whole
 * site stayed empty. Such a browser gets a memory that lasts until the page is closed. Imported first.
 */
class Memory implements Storage {
  private kept = new Map<string, string>();
  get length() { return this.kept.size; }
  key = (index: number) => [...this.kept.keys()][index] ?? null;
  getItem = (key: string) => this.kept.get(key) ?? null;
  setItem = (key: string, value: string) => { this.kept.set(key, String(value)); };
  removeItem = (key: string) => { this.kept.delete(key); };
  clear = () => this.kept.clear();
}

for (const name of ["localStorage", "sessionStorage"] as const) {
  try {
    window[name].getItem("");
  } catch {
    Object.defineProperty(window, name, { value: new Memory(), configurable: true });
  }
}

export {};
