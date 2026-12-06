import { useMemo } from 'react';
import { parseMarkdown, type Inline } from '../lib/markdown';

function Inlines({ parts }: { parts: Inline[] }) {
  return (
    <>
      {parts.map((p, i) => (p.bold ? <strong key={i}>{p.text}</strong> : <span key={i}>{p.text}</span>))}
    </>
  );
}

/**
 * Güvenli markdown: başlık, paragraf, liste ve kalın. Metin React düğümü olarak basılır;
 * ham HTML yorumlanmaz, innerHTML'e hiçbir şey yazılmaz. `baseLevel` ile başlıklar
 * sayfa başlığının altına kaydırılır (# → h{baseLevel}).
 */
export function Markdown({ source, baseLevel = 2 }: { source: string; baseLevel?: 1 | 2 | 3 }) {
  const blocks = useMemo(() => parseMarkdown(source), [source]);
  return (
    <div className="markdown">
      {blocks.map((b, i) => {
        if (b.type === 'heading') {
          const level = Math.min(6, baseLevel + b.level - 1);
          const Tag = `h${level}` as 'h2';
          return (
            <Tag key={i}>
              <Inlines parts={b.inlines} />
            </Tag>
          );
        }
        if (b.type === 'list')
          return (
            <ul key={i}>
              {b.items.map((it, j) => (
                <li key={j}>
                  <Inlines parts={it} />
                </li>
              ))}
            </ul>
          );
        return (
          <p key={i}>
            <Inlines parts={b.inlines} />
          </p>
        );
      })}
    </div>
  );
}
