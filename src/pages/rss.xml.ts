import rss from "@astrojs/rss";
import type { APIContext } from "astro";
import { SITE_CONFIG } from "../config";
import { getArticles, withBase } from "../utils/articles";

export async function GET(context: APIContext) {
  const articles = await getArticles();

  return rss({
    title: SITE_CONFIG.title,
    description: SITE_CONFIG.description,
    site: new URL(withBase("/"), context.site),
    items: articles.map(({ entry, theme, lastDate }) => ({
      title: entry.data.title,
      pubDate: lastDate,
      description: entry.data.summary,
      link: withBase(`/articles/${entry.id}/`),
      categories: [theme, ...entry.data.tags],
    })),
    customData: "<language>en</language>",
  });
}
