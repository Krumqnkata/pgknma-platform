export interface Greeting {
  text: string;
  art: "sun" | "moon";
}

/** A greeting for the visitor's local hour (0–23). Night owls get a wink instead of "good night". */
export const greetingFor = (hour: number): Greeting => {
  if (hour >= 5 && hour < 11) return { text: "Добро утро", art: "sun" };
  if (hour >= 11 && hour < 18) return { text: "Добър ден", art: "sun" };
  if (hour >= 18 && hour < 22) return { text: "Добър вечер", art: "moon" };
  return { text: "Още будувате", art: "moon" };
};

export const pickRandom = <T,>(items: readonly T[]): T => (
  items[Math.floor(Math.random() * items.length)]
);
