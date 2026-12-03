/**
 * Programming languages offered in the question editor / import UI.
 * Values must match Judge0 mappings in `backend/app/judge0_client.py`.
 */

export interface ProgrammingLanguageOption {
  value: string
  label: string
}

export const PROGRAMMING_LANGUAGE_OPTIONS: ProgrammingLanguageOption[] = [
  { value: 'c', label: 'C语言' },
  { value: 'cpp', label: 'C++' },
  { value: 'python', label: 'Python' },
  { value: 'python3', label: 'Python 3' },
  { value: 'java', label: 'Java' },
  { value: 'javascript', label: 'JavaScript' },
  { value: 'go', label: 'Go' },
  { value: 'rust', label: 'Rust' },
]

const LABEL_BY_VALUE: Record<string, string> = Object.fromEntries(
  PROGRAMMING_LANGUAGE_OPTIONS.map((item) => [item.value, item.label]),
)

/** Display name for a language key stored on the question. */
export function programmingLanguageLabel(language: string): string {
  const key = language.trim().toLowerCase()
  if (key === 'c++') return 'C++'
  return LABEL_BY_VALUE[key] ?? language
}

/** Map system language keys to Monaco editor language ids. */
export function monacoLanguageId(language: string): string {
  const key = language.trim().toLowerCase()
  if (key === 'c++' || key === 'cpp17') return 'cpp'
  if (key === 'python3') return 'python'
  if (key === 'js') return 'javascript'
  if (key === 'java17') return 'java'
  if (key === 'c' || key === 'cpp' || key === 'python' || key === 'java') return key
  if (key === 'javascript' || key === 'go' || key === 'rust') return key
  return 'plaintext'
}

/** Starter that compiles/runs under Judge0 (stdin → stdout). */
export function programmingStarterTemplate(language: string): string {
  const key = language.trim().toLowerCase()
  if (key === 'c') {
    return [
      '#include <stdio.h>',
      '',
      'int main(void) {',
      '    /* TODO: 从 stdin 读入，向 stdout 输出 */',
      '    return 0;',
      '}',
      '',
    ].join('\n')
  }
  if (key === 'cpp' || key === 'c++' || key === 'cpp17') {
    return [
      '#include <bits/stdc++.h>',
      'using namespace std;',
      '',
      'int main() {',
      '    ios::sync_with_stdio(false);',
      '    cin.tie(nullptr);',
      '    /* TODO: 从 stdin 读入，向 stdout 输出 */',
      '    return 0;',
      '}',
      '',
    ].join('\n')
  }
  if (key === 'python' || key === 'python3') {
    return [
      '# TODO: 从 stdin 读入，向 stdout 输出',
      '# example = input().strip()',
      '# print(example)',
      '',
    ].join('\n')
  }
  if (key === 'java' || key === 'java17') {
    return [
      'import java.util.*;',
      '',
      'public class Main {',
      '    public static void main(String[] args) {',
      '        Scanner in = new Scanner(System.in);',
      '        // TODO: 从 stdin 读入，向 stdout 输出',
      '    }',
      '}',
      '',
    ].join('\n')
  }
  if (key === 'javascript' || key === 'js') {
    return [
      'const fs = require("fs");',
      'const input = fs.readFileSync(0, "utf8").trim().split(/\\s+/);',
      '// TODO: 解析 input，向 stdout 输出',
      '// console.log(answer);',
      '',
    ].join('\n')
  }
  if (key === 'go') {
    return [
      'package main',
      '',
      'import (',
      '\t"bufio"',
      '\t"fmt"',
      '\t"os"',
      ')',
      '',
      'func main() {',
      '\treader := bufio.NewReader(os.Stdin)',
      '\t_ = reader',
      '\t// TODO: 从 stdin 读入，向 stdout 输出',
      '\tfmt.Println()',
      '}',
      '',
    ].join('\n')
  }
  if (key === 'rust') {
    return [
      'use std::io::{self, BufRead};',
      '',
      'fn main() {',
      '    let stdin = io::stdin();',
      '    let mut lines = stdin.lock().lines();',
      '    // TODO: 从 stdin 读入，向 stdout 输出',
      '}',
      '',
    ].join('\n')
  }
  return ''
}
