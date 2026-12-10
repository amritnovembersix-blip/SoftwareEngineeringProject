/**
 * Renders the small Markdown the class analyst writes: paragraphs, line breaks, bullet and numbered lists (nested
 * by indentation), ### and #### headings, **bold**, *italic* and `code`. It builds React elements (never raw HTML),
 * so text from the model can't inject markup. Anything else shows as plain text.
 */

const ITEM = /^([ \t]*)([-*•]|\d+[.)])\s+(.*)$/;
const HEADING = /^\s*(#{1,6})\s+(.*)$/;
const INLINE = /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\s][^*\n]*\*|_[^_\s][^_\n]*_)/g;

/** **bold**, *italic* and `code` inside one line. */
function inline(text, key) {
  return text.split(INLINE).map((part, i) => {
    const k = `${key}-${i}`;
    if (/^(\*\*|__).+\1$/.test(part)) return <strong key={k}>{part.slice(2, -2)}</strong>;
    if (/^`.+`$/.test(part)) return <code key={k}>{part.slice(1, -1)}</code>;
    if (/^([*_]).+\1$/.test(part)) return <em key={k}>{part.slice(1, -1)}</em>;
    return part;
  });
}

/** Groups lines into blocks: a list (consecutive items), a heading, or a paragraph (until a blank line). */
function blocks(text) {
  const out = [];
  let para = null;
  for (const line of text.replace(/\r\n/g, "\n").split("\n")) {
    const item = line.match(ITEM);
    const heading = !item && line.match(HEADING);
    if (item) {
      const entry = {
        indent: item[1].replace(/\t/g, "    ").length,
        ordered: /\d/.test(item[2]),
        text: item[3],
      };
      const last = out[out.length - 1];
      const first = last && last.kind === "list" && last.items[0];
      const sameList = first && (entry.indent > first.indent || entry.ordered === first.ordered);
      if (para === null && sameList) last.items.push(entry);
      else out.push({ kind: "list", items: [entry] });
      para = null;
    } else if (heading) {
      out.push({ kind: "h", level: heading[1].length, text: heading[2] });
      para = null;
    } else if (!line.trim()) {
      para = null;
    } else if (para) {
      para.lines.push(line);
    } else {
      para = { kind: "p", lines: [line] };
      out.push(para);
    }
  }
  return out;
}

/** Turns flat items into a tree: an item indented more than the one above it goes under that item. */
function nest(items) {
  const root = { children: [] };
  const stack = [{ indent: -1, node: root }];
  for (const item of items) {
    while (stack.length > 1 && item.indent <= stack[stack.length - 1].indent) stack.pop();
    const node = { ...item, children: [] };
    stack[stack.length - 1].node.children.push(node);
    stack.push({ indent: item.indent, node });
  }
  return root.children;
}

function List({ items, k }) {
  const Tag = items[0].ordered ? "ol" : "ul";
  return (
    <Tag>
      {items.map((item, j) => (
        <li key={j}>
          {inline(item.text, `${k}-${j}`)}
          {item.children.length > 0 && <List items={item.children} k={`${k}-${j}`} />}
        </li>
      ))}
    </Tag>
  );
}

export default function Markdown({ text }) {
  return (
    <div className="md">
      {blocks(text || "").map((b, i) => {
        if (b.kind === "list") return <List key={i} items={nest(b.items)} k={`${i}`} />;
        if (b.kind === "h") {
          const Tag = b.level <= 3 ? "h3" : "h4";
          return <Tag key={i}>{inline(b.text, `${i}`)}</Tag>;
        }
        return (
          <p key={i}>
            {b.lines.map((line, j) => (
              <span key={j}>
                {j > 0 && <br />}
                {inline(line, `${i}-${j}`)}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
