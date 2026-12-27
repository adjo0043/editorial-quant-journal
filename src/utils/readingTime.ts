export interface ReadingTimeResult {
  minutes: number;
  words: number;
  label: string;
}

const WORDS_PER_MINUTE = 200;

/**
 * Estimates reading time for technical MDX content containing prose,
 * LaTeX equations, tables, and fenced code blocks.
 */
export function calculateReadingTime(rawBody: string): ReadingTimeResult {
  if (!rawBody || !rawBody.trim()) {
    return { minutes: 1, words: 0, label: "1\u00a0min\u00a0read" };
  }

  let text = rawBody;

  // Remove MDX import/export declarations
  text = text.replace(/^\s*(?:import|export)\s+.*$/gm, " ");

  // Remove MDX comments
  text = text.replace(/\{\/\*[\s\S]*?\*\/\}/g, " ");

  // Count display math blocks as ~12 word-equivalents each to reflect reading effort
  let mathWordEquivalent = 0;
  text = text.replace(/\$\$[\s\S]*?\$\$/g, () => {
    mathWordEquivalent += 12;
    return " ";
  });

  // Count inline math expressions as ~3 word-equivalents each
  text = text.replace(/(?<!\$)\$(?!\$)([^$\n]+?)\$(?!\$)/g, () => {
    mathWordEquivalent += 3;
    return " ";
  });

  // Keep identifiers inside fenced code blocks while stripping fence markers
  text = text.replace(/```[^\n]*\n([\s\S]*?)```/g, (_match, code: string) => {
    return ` ${code.replace(/[^A-Za-z0-9_]+/g, " ")} `;
  });

  // Strip JSX/HTML tags (e.g., <Figure ... />) while preserving caption text if present
  text = text.replace(/<[^>]+>/g, " ");

  // Strip markdown link URLs while keeping visible link text
  text = text.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");

  // Strip footnote markers and markdown formatting symbols
  text = text.replace(/\[\^[^\]]+\]/g, " ");
  text = text.replace(/[#*_~`>|\\-]+/g, " ");

  const proseWords = text
    .trim()
    .split(/\s+/)
    .filter((token) => token.length > 0).length;

  const totalWords = proseWords + mathWordEquivalent;
  const minutes = Math.max(1, Math.ceil(totalWords / WORDS_PER_MINUTE));

  return {
    minutes,
    words: totalWords,
    label: `${minutes}\u00a0min\u00a0read`,
  };
}
