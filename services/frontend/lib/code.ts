/** Finds code that the model wrote without a code fence, and adds the fence.
 *
 *  Without one, Markdown joins the lines of a program into a paragraph and turns
 *  its comments into headings. A stretch counts as code only if at least one line
 *  can hardly be anything else (SURE). Its neighbours then need less proof. */

const SURE: [language: string, line: RegExp][] = [
  ['python', /^(?:async )?def \w+\s*\(|^class \w+ ?(?:\[.*?\])?(?:\(.*|:)$|^from [\w.]+ import [\w*(]|^import [\w.]+(?: as \w+)?(?:, ?[\w.]+(?: as \w+)?)*$|^if __name__ ?==|^print\(.*\)$|^for [\w, ()]+ in .*[\w)\]]:$/],
  ['javascript', /^(?:export )?(?:default )?(?:async )?function\*? ?\w*\(.*\{|^class \w+(?: extends [\w.]+)? \{|^const (?:\w+|[{[][^=]*[}\]]) = |^(?:let|var) \w+ = .*[;{([]$|^console\.\w+\(|^import .+ from ['"]/],
  ['cpp', /^#include\s*[<"]|^using namespace \w+;|^(?:int|void) main\s*\(/],
  ['java', /^(?:public|private|protected) (?:static |final |abstract )*(?:class|interface|enum|[\w<>[\]]+ \w+\s*\()|^import [\w.]+(?:\.\*)?;/],
  ['go', /^package \w+$|^func (?:\(.*?\) )?\w+\(/],
  ['rust', /^(?:pub )?fn \w+(?:<.*?>)?\(/],
  ['sql', /^(?:SELECT\b(?! [a-z]+ [a-z]+ [a-z]+)|CREATE TABLE |INSERT INTO |UPDATE \w+ SET |DELETE FROM |ALTER TABLE )/],
  ['html', /^<!DOCTYPE html|^<(?:html|head|body|div|script|style|form)\b[^>]*>/i],
  ['bash', /^#!\/|^(?:sudo )?(?:pip3?|npm|apt|apt-get|brew) install [\w@./=-]+(?: [\w@./=-]+)*$|^git clone \S+$/],
];

/** Enough beside a line that is surely code. */
const LIKELY = new RegExp([
  String.raw`^[A-Za-z_$][\w.$]*(?:\[.*?\])?(?:, ?\w+)*(?:: ?[\w[\], ]+)? ?(?:[-+*/%|&]|\/\/|\*\*)?=(?!=) ?\S`, // x = 1
  String.raw`^(?:await |new |del )?[A-Za-z_$][\w.$]*(?:\[.*?\])?\(.*(?:[)\](\[{,;:]|["'])$`, // call(…)
  String.raw`^(?:if|elif|for|while|with|except|match|case)\b.*[:{]$`,
  String.raw`^(?:try|else|finally|except):$`,
  String.raw`^(?:return|raise|yield|assert|global|nonlocal)\b(?!.*[a-z]\.$)`,
  String.raw`^(?:pass|break|continue|do|then|fi|done|end)$`,
  String.raw`^#(?!#)|^\/\/|^\/\*|^\*\/|^--\s|^"""|^'''|^@\w`, // comments, docstrings, decorators
  String.raw`^[)\]}]|[;{]$`,
  String.raw`^<[/!a-zA-Z][^>]*>`,
  String.raw`^(?:FROM|WHERE|AND|OR|ORDER BY|GROUP BY|HAVING|LIMIT|VALUES|SET|(?:LEFT |RIGHT |INNER |OUTER |CROSS )?JOIN)\b`,
].join('|'));

const COMMENT = /^(?:#|\/\/|--\s)/;
/** The last line of a reply still being written: could it yet turn into code? */
const COULD_START = /^(?:(?:async )?def|import|#include|const|function|public class)(?: \S*)?$/;
const COULD_CONTINUE = /^(?:\S+ ?(?:[-+*\/]?= ?)?|(?:if|elif|for|while|with|except|return|raise|from|import|class|def|const|let|var|function|print)\b.*)$/;

const FENCE = /^ {0,3}(```+|~~~+)(.*)$/;
const LANGUAGE_NAME = /^(?:python3?|javascript|js|typescript|java|c\+\+|cpp|go|rust|sql|html|bash|shell)$/i;
const ALIASES: Record<string, string> = { python3: 'python', js: 'javascript', 'c++': 'cpp', shell: 'bash' };

const sureLanguage = (line: string) => SURE.find(([, pattern]) => pattern.test(line))?.[0];

export function fenceBareCode(text: string, streaming = false): string {
  const lines = text.split('\n');
  const fences = lines.filter((l) => FENCE.test(l)).length;
  const out: string[] = [];
  let fencesSeen = 0;
  let open = ''; // the fence we are inside, if any

  for (let i = 0; i < lines.length; ) {
    const mark = FENCE.exec(lines[i]);
    if (mark) {
      fencesSeen++;
      if (!open) open = mark[1];
      else if (mark[1][0] === open[0] && mark[1].length >= open.length && !mark[2].trim()) open = '';
    }
    const run = open || mark ? null : readRun(lines, i, streaming);
    if (!run) {
      out.push(lines[i++]);
      continue;
    }
    let language = run.language;
    const before = out[out.length - 1]?.trim() ?? '';
    if (LANGUAGE_NAME.test(before)) {
      out.pop();
      language = ALIASES[before.toLowerCase()] ?? before.toLowerCase();
    }
    // A blank line first, so that a list or paragraph above does not absorb the block.
    if (out.length && out[out.length - 1].trim()) out.push('');
    const code = lines.slice(i, run.end);
    const longest = Math.max(2, ...code.map((l) => /`+/.exec(l)?.[0].length ?? 0));
    const fence = '`'.repeat(longest + 1);
    out.push(fence + language, ...code, fence);
    i = run.end;
    // The model sometimes closes a fence that it never opened.
    if (/^ {0,3}```+\s*$/.test(lines[i] ?? '') && (fences - fencesSeen) % 2 === 1) {
      fencesSeen++;
      i++;
    }
    if ((lines[i] ?? '').trim()) out.push('');
  }
  return out.join('\n');
}

/** The stretch of code that starts at this line, or null. */
function readRun(lines: string[], start: number, streaming: boolean): { end: number; language: string } | null {
  if (!lines[start].trim() || /^\s/.test(lines[start])) return null;
  let language = '';
  let end = start; // one past the last line that is code
  let quote = ''; // inside a triple-quoted string

  for (let i = start; i < lines.length; i++) {
    const line = lines[i].trimEnd();
    const code = line.replace(/(\S)\s+(?:#|\/\/) .*$/, '$1'); // print(f(10))  # True
    if (FENCE.test(line) && !quote) break;
    if (!line) {
      // Comments, then a gap, then no code yet: that was a heading, not a comment.
      if (!language && lines.slice(start, i).every((l) => COMMENT.test(l))) return null;
      continue;
    }
    const writing = streaming && i === lines.length - 1;
    const sure = quote ? undefined : sureLanguage(line) ?? sureLanguage(code);
    const isCode = quote || sure || LIKELY.test(line) || LIKELY.test(code) || (/^\s/.test(line) && end > start)
      || (writing && (language ? COULD_CONTINUE : COULD_START).test(line));
    if (!isCode) break;
    if (sure) language ||= sure;
    else if (writing && !language && COULD_START.test(line)) language = 'python';
    for (const [found] of line.matchAll(/"""|'''/g)) {
      if (!quote) quote = found;
      else if (quote === found) quote = '';
    }
    end = i + 1;
  }
  if (!language) return null;
  // Comments at the very end introduce the prose that follows, unless more may come.
  if (!(streaming && end === lines.length)) {
    while (end > start && (!lines[end - 1].trim() || COMMENT.test(lines[end - 1])) && lines.slice(end).some((l) => l.trim())) end--;
  }
  return { end, language };
}
