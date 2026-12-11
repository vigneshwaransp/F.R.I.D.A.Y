import React from 'react';

interface FormattedTextProps {
  text: string;
}

function renderInline(line: string): React.ReactNode[] {
  const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 rounded bg-white/10 font-mono-tech text-[0.85em] text-zinc-100 border border-white/15"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const FormattedText: React.FC<FormattedTextProps> = ({ text }) => {
  const lines = (text || '').split('\n');
  return (
    <div className="space-y-2 leading-relaxed">
      {lines.map((line, i) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={i} className="h-1" />;
        if (/^[-*]\s+/.test(trimmed)) {
          return (
            <div key={i} className="flex items-start gap-2.5 text-left">
              <span className="mt-2.5 w-1 h-1 rounded-full bg-white/70 shrink-0" />
              <span>{renderInline(trimmed.replace(/^[-*]\s+/, ''))}</span>
            </div>
          );
        }
        return <p key={i}>{renderInline(line)}</p>;
      })}
    </div>
  );
};
