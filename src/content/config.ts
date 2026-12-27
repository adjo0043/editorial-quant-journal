import { defineCollection, z } from "astro:content";

const articles = defineCollection({
  type: "content",
  schema: z.object({
    title: z.string().min(1),
    subtitle: z.string().min(1),
    date: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    tags: z.array(z.string().min(1)),
    summary: z.string().min(1),
    repoUrl: z.string().url().optional(),
    pdfUrl: z.string().url().optional(),
    status: z.enum(["draft", "published"]),
  }),
});

export const collections = {
  articles,
};
