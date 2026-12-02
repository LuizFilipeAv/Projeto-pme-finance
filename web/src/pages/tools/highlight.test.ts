import { describe, expect, it } from 'vitest';
import { tokenizeJson } from './highlight';

const significant = (source: string) =>
  tokenizeJson(source)
    .filter((token) => token.type !== 'plain')
    .map((token) => `${token.type}:${token.value}`);

describe('tokenizeJson', () => {
  it('separates keys, strings, numbers, literals and punctuation', () => {
    expect(significant('{"name": "Ipê", "cents": -123, "ok": true, "none": null}')).toEqual([
      'punct:{',
      'key:"name"',
      'punct::',
      'string:"Ipê"',
      'punct:,',
      'key:"cents"',
      'punct::',
      'number:-123',
      'punct:,',
      'key:"ok"',
      'punct::',
      'literal:true',
      'punct:,',
      'key:"none"',
      'punct::',
      'literal:null',
      'punct:}',
    ]);
  });

  it('does not turn a colon inside a string value into a key', () => {
    expect(significant('["a", "b: c", 1]')).toEqual([
      'punct:[',
      'string:"a"',
      'punct:,',
      'string:"b: c"',
      'punct:,',
      'number:1',
      'punct:]',
    ]);
  });

  it('keeps escaped quotes inside strings and rebuilds the source', () => {
    const source = '{\n  "q": "a\\"b",\n  "n": 1e3\n}';
    expect(significant(source)).toEqual([
      'punct:{',
      'key:"q"',
      'punct::',
      'string:"a\\"b"',
      'punct:,',
      'key:"n"',
      'punct::',
      'number:1e3',
      'punct:}',
    ]);
    expect(
      tokenizeJson(source)
        .map((token) => token.value)
        .join(''),
    ).toBe(source);
  });
});
