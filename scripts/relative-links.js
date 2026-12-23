// scripts/relative-links.js — a markdownlint rule: every link and image to a file of this repository names one that is
// there. .markdownlint-cli2.jsonc turns it on; for the generated files it leaves out, a test calls problem() itself.
//
// It reads links, images, link definitions, and the href and src of HTML tags, from the parser markdownlint already
// uses. An address on the web (https:, mailto:) is not opened. A #heading in the same file is checked by markdownlint's
// own MD051; one in another file is not checked.
import { existsSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';

const DESTINATIONS = new Set(['resourceDestinationString', 'definitionDestinationString']);
const ON_THE_WEB = /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i;
const ATTRIBUTE = /\s(?:href|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))/gi;
const ROOT = resolve(import.meta.dirname, '..');

const isTag = (token) => token.type === 'htmlText' || token.type === 'htmlFlow';

function* tokensIn(tokens) {
  for (const token of tokens) {
    yield token;
    if (!isTag(token)) yield* tokensIn(token.children);   // a tag is read whole, once
  }
}

// The addresses a file names, each with its line.
function* addresses(tokens) {
  for (const token of tokensIn(tokens)) {
    if (DESTINATIONS.has(token.type)) yield [token.text.replace(/\\([!-/:-@[-`{-~])/g, '$1'), token.startLine];
    if (isTag(token)) {
      const text = token.text.replace(/<!--[\s\S]*?-->/g, (comment) => comment.replace(/[^\n]/g, ' '));
      for (const found of text.matchAll(ATTRIBUTE)) {
        yield [found[1] ?? found[2] ?? found[3], token.startLine + text.slice(0, found.index).split('\n').length - 1];
      }
    }
  }
}

function decoded(path) {
  try {
    return decodeURIComponent(path);
  } catch {
    return path;   // a lone %: the name as written
  }
}

// What is wrong with an address in a file, or null.
export function problem(address, file, root = ROOT) {
  const path = decoded(address.replace(/[?#].*$/s, ''));
  if (ON_THE_WEB.test(address) || path === '') return null;
  const target = path.startsWith('/') ? join(root, path) : resolve(dirname(file), path);
  if (relative(root, target).split(/[\\/]/)[0] === '..') return `${address} leads out of the repository`;
  return existsSync(target) ? null : `${address} is not there`;
}

export default {
  names: ['relative-links'],
  description: 'Links to files of this repository name one that is there',
  tags: ['links'],
  parser: 'micromark',
  function: (params, onError) => {
    for (const [address, lineNumber] of addresses(params.parsers.micromark.tokens)) {
      const detail = problem(address, resolve(params.name));
      if (detail) onError({ lineNumber, detail });
    }
  },
};
