export type JsonTokenType = 'key' | 'string' | 'number' | 'literal' | 'punct' | 'plain';

export interface JsonToken {
  type: JsonTokenType;
  value: string;
}

const tokenPattern =
  /("(?:\\.|[^"\\])*")|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b|([{}[\],:])/g;

export function tokenizeJson(source: string): JsonToken[] {
  const tokens: JsonToken[] = [];
  let lastIndex = 0;
  tokenPattern.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = tokenPattern.exec(source)) !== null) {
    if (match.index > lastIndex) {
      tokens.push({ type: 'plain', value: source.slice(lastIndex, match.index) });
    }

    const value = match[0];
    let type: JsonTokenType;
    if (match[1] !== undefined) {
      const rest = source.slice(match.index + value.length);
      type = /^\s*:/.test(rest) ? 'key' : 'string';
    } else if (match[2] !== undefined) {
      type = 'number';
    } else if (match[3] !== undefined) {
      type = 'literal';
    } else {
      type = 'punct';
    }

    tokens.push({ type, value });
    lastIndex = match.index + value.length;
  }

  if (lastIndex < source.length) {
    tokens.push({ type: 'plain', value: source.slice(lastIndex) });
  }

  return tokens;
}
