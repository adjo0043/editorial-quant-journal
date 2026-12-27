import { getCollection, type CollectionEntry } from "astro:content";
import themes from "../themes.json";
import { calculateReadingTime } from "./readingTime";

export type ArticleEntry = CollectionEntry<"articles">;

/**
 * Published articles, most recent activity first.
 * Drafts are included in `npm run dev` only, so they can be previewed.
 */
export async function getArticles() {
  const entries = await getCollection(
    "articles",
    ({ data }) => data.status === "published" || import.meta.env.DEV,
  );

  return entries
    .map((entry) => ({
      entry,
      theme: themeLabel(entry.data.theme),
      lastDate: entry.data.updatedDate ?? entry.data.date,
      readingTime: calculateReadingTime(entry.body ?? ""),
    }))
    .sort(
      (a, b) => b.lastDate.getTime() - a.lastDate.getTime() || a.entry.id.localeCompare(b.entry.id),
    );
}

export type Article = Awaited<ReturnType<typeof getArticles>>[number];

export function themeLabel(id: string): string {
  return themes.find((theme) => theme.id === id)?.label ?? id;
}

/** Themes that have at least one article, in the order of src/themes.json. */
export function countThemes(articles: Article[]) {
  return themes
    .map((theme) => ({
      ...theme,
      count: articles.filter(({ entry }) => entry.data.theme === theme.id).length,
    }))
    .filter((theme) => theme.count > 0);
}

export function getAllTags(articles: Article[]): string[] {
  return [...new Set(articles.flatMap(({ entry }) => entry.data.tags))].sort((a, b) =>
    a.localeCompare(b),
  );
}

/** YYYY-MM-DD in UTC, for `datetime` attributes. */
export function formatIsoDate(date: Date): string {
  return date.toISOString().slice(0, 10);
}

/** For example "14 Mar 2026". */
export function formatEditorialDate(date: Date): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

/** Adds the site's base path to a root-relative path. */
export function withBase(path: string): string {
  if (!path.startsWith("/")) return path;
  return import.meta.env.BASE_URL.replace(/\/$/, "") + path;
}
