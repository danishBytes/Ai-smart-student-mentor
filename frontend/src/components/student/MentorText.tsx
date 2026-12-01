import type { ReactNode } from 'react';
import { ExternalLink } from './ui';

// Minimal, safe Markdown subset for Mentor answers: paragraphs, headings, "-"/"*" and numbered
// lists, fenced code, `code`, **bold**, _italic_ notes and [S1] citation markers. Everything
// renders as React text nodes, so model output can never inject HTML.
function inline(text: string, keyPrefix: string): ReactNode[] {
  // _italic_ only at word boundaries, so snake_case identifiers stay as they are.
  // [label](https://...) links: the server keeps only URLs from the student's record or cited
  // sources, and ExternalLink re-checks the scheme.
  const parts = text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|\[S\d+\]|\[[^\]\n]{1,200}\]\(https?:\/\/[^)\s]+\)|(?<![\w])_[^_\n]+_(?![\w]))/g);
  return parts.filter(Boolean).map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    const link = part.match(/^\[([^\]\n]{1,200})\]\((https?:\/\/[^)\s]+)\)$/);
    if (link) return <ExternalLink key={key} url={link[2]}>{link[1]}</ExternalLink>;
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) return <code key={key} className="rounded bg-purple-50 px-1 font-mono text-[0.9em]">{part.slice(1, -1)}</code>;
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) return <strong key={key}>{part.slice(2, -2)}</strong>;
    if (/^_[^_\n]+_$/.test(part)) return <em key={key} className="text-sm text-gray-600">{part.slice(1, -1)}</em>;
    if (/^\[S\d+\]$/.test(part)) return <sup key={key} className="ml-0.5 font-semibold text-purple-700" aria-label={`Source ${part.slice(2, -1)}`}>{part}</sup>;
    return part;
  });
}

type Block = { kind: 'p' | 'h' | 'ul' | 'ol' | 'code'; lines: string[]; sub: string[][]; start?: number };

function blocks(text: string): Block[] {
  const out: Block[] = [];
  let current: Block | null = null;
  let fence = false;
  const push = (kind: Block['kind'], line: string) => {
    if (!current || current.kind !== kind || kind === 'h') { current = { kind, lines: [], sub: [] }; out.push(current); }
    current.lines.push(line);
    current.sub.push([]);
  };
  for (const raw of text.replace(/\r\n/g, '\n').split('\n')) {
    if (raw.trim().startsWith('```')) {
      fence = !fence;
      if (fence) { current = { kind: 'code', lines: [], sub: [] }; out.push(current); } else current = null;
      continue;
    }
    if (fence) { current!.lines.push(raw); continue; }
    const line = raw.trim();
    if (!line) { current = null; continue; }
    const heading = line.match(/^#{1,4}\s+(.*)$/);
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const numbered = line.match(/^(\d+)[.)]\s+(.*)$/);
    if (heading) push('h', heading[1]);
    else if (bullet && /^\s{2,}/.test(raw) && current?.kind === 'ol') current.sub[current.sub.length - 1].push(bullet[1]);
    else if (bullet) push('ul', bullet[1]);
    else if (numbered) {
      push('ol', numbered[2]);
      const list = out[out.length - 1];
      if (list.lines.length === 1) list.start = Number(numbered[1]);
    }
    else if (current && (current.kind === 'ul' || current.kind === 'ol')) current.lines[current.lines.length - 1] += ' ' + line;
    else push('p', line);
  }
  return out;
}

export function MentorText({ text }: { text: string }) {
  return <div className="space-y-3 break-words">{blocks(text).map((block, b) => {
    const key = `b${b}`;
    if (block.kind === 'code') return <pre key={key} className="overflow-x-auto rounded-lg bg-gray-900 p-3 text-sm text-gray-100"><code>{block.lines.join('\n')}</code></pre>;
    if (block.kind === 'h') return <p key={key} className="font-bold">{inline(block.lines[0], key)}</p>;
    if (block.kind === 'ul') return <ul key={key} className="list-disc space-y-1 pl-5">{block.lines.map((l, i) => <li key={i}>{inline(l, `${key}-${i}`)}</li>)}</ul>;
    if (block.kind === 'ol') return <ol key={key} start={block.start} className="list-decimal space-y-1 pl-5">{block.lines.map((l, i) => <li key={i}>{inline(l, `${key}-${i}`)}{block.sub[i].length > 0 && <ul className="mt-1 list-disc space-y-1 pl-5">{block.sub[i].map((s, j) => <li key={j}>{inline(s, `${key}-${i}-${j}`)}</li>)}</ul>}</li>)}</ol>;
    return <p key={key}>{block.lines.map((l, i) => <span key={i}>{i > 0 && <br />}{inline(l, `${key}-${i}`)}</span>)}</p>;
  })}</div>;
}
