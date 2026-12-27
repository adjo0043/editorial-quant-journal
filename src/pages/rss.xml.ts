import rss from "@astrojs/rss";
import type { APIContext } from "astro";
import { SITE_CONFIG } from "../config";
import { getPublishedArticles, withBase } from "../utils/articles";

export async function GET(context: APIContext) {
  const articles = await getPublishedArticles();

  return rss({
    title: SITE_CONFIG.title,
    description: SITE_CONFIG.description,
    site: context.site ?? SITE_CONFIG.siteUrl,
    items: articles.map(({ entry, slug }) => ({
      title: entry.data.title,
      pubDate: entry.data.date,
      description: entry.data.summary,
      link: withBase(`/articles/${slug}/`),
      categories: entry.data.tags,
    })),
    customData: "<language>en-us</language>",
  });
}
