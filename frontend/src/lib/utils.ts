import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { format, formatDistanceToNowStrict, isPast, parseISO } from "date-fns";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("");
}

export function fmtDate(value?: string | null, pattern = "MMM d") {
  if (!value) return "";
  return format(parseISO(value), pattern);
}

export function fromNow(value?: string | null) {
  if (!value) return "";
  return formatDistanceToNowStrict(parseISO(value), { addSuffix: true });
}

export function isOverdue(due?: string | null, doneCategory?: boolean) {
  if (!due || doneCategory) return false;
  return isPast(parseISO(due + "T23:59:59"));
}

export function pluralize(n: number, word: string, plural = word + "s") {
  return `${n} ${n === 1 ? word : plural}`;
}
