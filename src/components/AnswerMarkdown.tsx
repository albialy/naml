import { memo, useMemo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import { fromMarkdown } from "mdast-util-from-markdown";
import type { Nodes } from "mdast";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";
import "./AnswerMarkdown.css";

// CommonMark consumes the backslashes in LaTeX delimiters before rendering.
// Translate paired delimiters in prose while leaving code samples verbatim.
function normalizeMath(source: string) {
  if (!source.includes("\\(") && !source.includes("\\[")) return source;
  const ranges: [number, number][] = [];
  function walk(node: Nodes) {
    if (node.type === "code" || node.type === "inlineCode" || node.type === "html") {
      const start = node.position?.start.offset;
      const end = node.position?.end.offset;
      if (start !== undefined && end !== undefined) ranges.push([start, end]);
    } else if ("children" in node) {
      node.children.forEach(walk);
    }
  }
  walk(fromMarkdown(source));
  const prose = (s: string) => s
    .replace(/(?<!\\)\\\[([\s\S]*?)(?<!\\)\\\]/g, (_, math: string) => "\n\n$$\n" + math.trim() + "\n$$\n\n")
    .replace(/(?<!\\)\\\(([\s\S]*?)(?<!\\)\\\)/g, (_, math: string) => "$$" + math.trim() + "$$");
  let result = "";
  let cursor = 0;
  for (const [start, end] of ranges) {
    result += prose(source.slice(cursor, start)) + source.slice(start, end);
    cursor = end;
  }
  return result + prose(source.slice(cursor));
}

const table: Components["table"] = ({ children }) => (
  <div className="answer-table"><table>{children}</table></div>
);

export const AnswerMarkdown = memo(function AnswerMarkdown({ children, components }: { children: string; components?: Components }) {
  const content = useMemo(() => normalizeMath(children), [children]);
  return <div className="answer-markdown">
    <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]} components={{ table, ...components }}>
      {content}
    </ReactMarkdown>
  </div>;
});
