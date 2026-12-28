"""Check lesson navigation or compare the annotated excerpts with local sources."""

import argparse
import hashlib
import json
import os
import re
import sys
import textwrap
import zipfile
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCES = json.loads((ROOT / 'tools/sources.json').read_text(encoding='utf-8'))
UPSTREAM = json.loads((ROOT / 'tools/upstream.json').read_text(encoding='utf-8'))
LANGUAGES = {'java': '.java', 'kotlin': '.kt', 'c': '.c', 'cpp': '.cpp', 'text': ('.bp', '.textproto')}
GRADLE = Path(os.environ.get('GRADLE_USER_HOME', Path.home() / '.gradle'))
CACHE = GRADLE / 'caches/modules-2/files-2.1'
SDK = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
           or Path.home() / ('Library/Android/sdk' if sys.platform == 'darwin' else 'Android/Sdk'))
ANDROID = SDK / 'sources/android-35'
EXCERPT = re.compile(
    r'^\*\*源码 · ([^\n]+?)\*\*\s+`(\w+)!([^:`\n]+):(\d+)-(\d+)`\n\n'
    r'```(java|kotlin|c|cpp|text)\n// 导读：[^\n]+\n(.*?)\n```$', re.M | re.S)


def read(path):
    return path.read_text(encoding='utf-8')


@lru_cache(None)
def source_jar(key):
    coord, digest = SOURCES[key]
    group, module, version = coord.split(':')
    jar = f'{module}-{version}-sources.jar'
    candidates = [ROOT / '.sources' / jar, *(CACHE / group / module / version).glob('*/' + jar)]
    for path in candidates:
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            return path
    raise ValueError(f'缺少匹配的 .sources/{jar} 或 SHA-256 不符，见 SOURCES.md')


@lru_cache(None)
def lines(key, file):
    if key in UPSTREAM:
        path = ROOT / '.sources/upstream' / key / file
        record = UPSTREAM[key]
        if (not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != record['files'][file]
                or not SOURCES[key][0].endswith(record['commit'][:12])):
            raise ValueError(f'{key}!{file} 缺失或校验失败，见 SOURCES.md')
        return read(path).splitlines()
    if key == 'a':
        props = ANDROID / 'source.properties'
        if not props.exists() or 'Pkg.Revision=1' not in read(props).splitlines():
            raise ValueError(f'需要 SDK Sources API 35 rev 1，请检查 ANDROID_HOME：{ANDROID}')
        return read(ANDROID / file).splitlines()
    with zipfile.ZipFile(source_jar(key)) as archive:
        return archive.read(file).decode('utf-8').splitlines()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_docs(lessons):
    expected = {p.name for p in lessons}
    roadmap = read(ROOT / 'ROADMAP.md')
    contents = read(ROOT / 'CONTENTS.md')
    ordered = re.findall(r'^\| \d+ \| \d+ \| .*?\]\(lessons/([^)]+)\)', contents, re.M)
    require(len(ordered) == len(expected) and set(ordered) == expected, '内容目录需逐课列出且无重复')
    require(ordered == re.findall(r'^- .*?\]\(lessons/([^)]+)\)', roadmap, re.M), '路线与目录顺序不同')
    for folder in ('exercises', 'answers'):
        files = {p.name for p in (ROOT / folder).glob('*.md')}
        require(files == expected, f'{folder} 与讲义不匹配：{files ^ expected}')
    for i, lesson in enumerate(lessons, 1):
        name, md = lesson.name, read(lesson)
        position = ordered.index(name)
        for peer in (position - 1, position + 1):
            if 0 <= peer < len(ordered):
                require(f']({ordered[peer]})' in md, f'{name} 缺少相邻课程导航')
        chart = re.search(r'```mermaid\nsequenceDiagram\n(.*?)\n```', md, re.S)
        require(chart, f'{name} 缺少 Mermaid 时序图')
        people = set(re.findall(r'participant (\w+) as ', chart[1]))
        arrows = re.findall(r'^\s*(\w+)-{1,2}>>(\w+): .+$', chart[1], re.M)
        require(len(arrows) >= 3 and all({a, b} <= people for a, b in arrows), f'{name} 时序图参与者有误')
        require(name.startswith(f'{i:02}-') and f'(lessons/{name})' in roadmap, f'检查顺序和路线：{name}')
        for section in ('先走调用链', '对着源码推演', '设计模式与取舍', '易混点与验证'):
            require('## ' + section in md, f'{name} 缺少 {section}')
        for principle in ('SRP', 'OCP', 'LSP', 'ISP', 'DIP', 'LoD'):
            require(f'| {principle} |' in md, f'{name} 缺少 {principle}')
        for folder in ('exercises', 'answers'):
            questions = read(ROOT / folder / name)
            require(re.findall(r'^## (\d+)\.', questions, re.M) == ['1', '2', '3'],
                    f'{folder}/{name} 题号有误')
    for folder in ('.', 'labs', 'lessons', 'answers', 'exercises'):
        for path in (ROOT / folder).glob('*.md'):
            md = read(path)
            require(md.count('```') % 2 == 0, f'{path} 代码块未闭合')
            prose = re.sub(r'```.*?```', '', md, flags=re.S)
            for link in re.findall(r'\]\(([^)]+)\)', prose):
                if '://' not in link and not link.startswith('#'):
                    require((path.parent / link.split('#')[0]).is_file(), f'{path} 断链：{link}')


def check_excerpts(lesson, mode, context):
    md = read(lesson)
    matches = EXCERPT.findall(md)
    require(len(matches) >= 2 and len(matches) == md.count('**源码 · '), f'{lesson.name} 摘录格式有误')
    for label, key, file, first, last, lang, snippet in matches:
        low, high = int(first), int(last)
        ref = f'{lesson.name} {key}!{file}:{first}-{last}'
        require(label == SOURCES[key][0].split(':', 1)[-1], f'{ref} 版本标签不符')
        require(not Path(file).is_absolute() and '..' not in Path(file).parts, f'{ref} 非法路径')
        require(file.endswith(LANGUAGES[lang]), f'{ref} 语言与文件不符')
        require(low > 0 and high - low + 1 == len(snippet.splitlines()), f'{ref} 行数不符')
        if mode == 'check':
            continue
        original = lines(key, file)
        block = textwrap.dedent('\n'.join(original[low - 1:high])).rstrip()
        require(block == snippet, f'{ref} 摘录与本机源码不符')
        if mode == 'show':
            print(f'\n{label} · {file}:{low}-{high}')
            for i in range(max(1, low - context), min(len(original), high + context) + 1):
                print('>' if low <= i <= high else ' ', f'{i:5}', original[i - 1])
    return len(matches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['check', 'verify', 'show'])
    parser.add_argument('number', nargs='?', type=int)
    parser.add_argument('-C', '--context', type=int, default=5)
    args = parser.parse_args()
    lessons = sorted((ROOT / 'lessons').glob('*.md'))
    if args.mode == 'show':
        if not args.number or not 1 <= args.number <= len(lessons) or args.context < 0:
            parser.error('示例：show 08 -C 8')
        lessons = [lessons[args.number - 1]]
    else:
        if args.number is not None:
            parser.error('只有 show 接受课号')
        require(lessons, '未找到讲义')
        check_docs(lessons)
    total = sum(check_excerpts(p, args.mode, args.context) for p in lessons)
    mode = '含原文核对' if args.mode != 'check' else '结构和链接，不含原文核对'
    print(f'通过：{len(lessons)} 课，{total} 段源码（{mode}）。')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f'检查失败：{exc}')
