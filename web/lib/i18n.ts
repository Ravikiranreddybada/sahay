import en from "@/messages/en.json";
import hi from "@/messages/hi.json";
import hinglish from "@/messages/hinglish.json";

export const messages = { en, hi, hinglish } as const;
export type Locale = keyof typeof messages;
export type Messages = (typeof messages)[Locale];

export const localeLabels: Record<Locale, string> = {
  en: "English",
  hi: "हिन्दी",
  hinglish: "Hinglish",
};

export function localizedExample(label: string, copy: Messages) {
  return (copy.examples as Record<string, string>)[label] ?? label;
}
