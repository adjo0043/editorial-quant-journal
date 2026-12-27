import { getCollection, type CollectionEntry } from "astro:content";
import { calculateReadingTime, type ReadingTimeResult } from "./readingTime";

export type ArticleEntry = CollectionEntry<"articles">;

export interface PublishedArticle {
  entry: ArticleEntry;
  slug: string;
  readingTime: ReadingTimeResult;
}

/**
 * Returns only published articles sorted reverse-chronologically by date.
 */
export async function getPublishedArticles(): Promise<PublishedArticle[]> {
  const allArticles = await getCollection("articles");

  return allArticles
    .filter((entry) => entry.data.status === "published")
    .sort((a, b) => {
      const timeDiff = b.data.date.getTime() - a.data.date.getTime();
      if (timeDiff !== 0) {
        return timeDiff;
      }
      return a.slug.localeCompare(b.slug);
    })
    .map((entry) => ({
      entry,
      slug: entry.slug,
      readingTime: calculateReadingTime(entry.body),
    }));
}

/**
 * Collects unique tags across the given articles in alphabetical order.
 */
export function getAllTags(articles: PublishedArticle[]): string[] {
  const tagSet = new Set<string>();
  for (const article of articles) {
    for (const tag of article.entry.data.tags) {
      const normalized = tag.trim();
      if (normalized.length > 0) {
        tagSet.add(normalized);
      }
    }
  }
  return Array.from(tagSet).sort((a, b) => a.localeCompare(b));
}

/**
 * Formats a Date in UTC as YYYY-MM-DD for tabular technical metadata.
 */
export function formatIsoDate(date: Date): string {
  const year = date.getUTCFullYear();
  const month = String(date.getUTCMonth() + 1).padStart(2, "0");
  const day = String(date.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

/**
 * Formats a Date in UTC as a concise human-readable monograph date (e.g. "14 Mar 2026").
 */
export function formatEditorialDate(date: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

/**
 * Prefixes local root-relative paths with Astro's configured BASE_URL.
 * Leaves external URLs, protocol-relative URLs, mailto, and hash links untouched.
 */
export function withBase(path: string): string {
  if (
    !path ||
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("mailto:") ||
    path.startsWith("#")
  ) {
    return path;
  }

  const base = import.meta.env.BASE_URL || "/";
  const cleanBase = base.endsWith("/") ? base.slice(0, -1) : base;
  const cleanPath = path.startsWith("/") ? path : `/${path}`;

  if (cleanBase === "" || cleanBase === "/") {
    return cleanPath;
  }

  if (cleanPath === "/") {
    return `${cleanBase}/`;
  }

  return `${cleanBase}${cleanPath}`;
}
