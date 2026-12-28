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
GRADLE = Path(os.environ.get('GRADLE_USER_HOME', Path.home() / '.gradle'))
CACHE = GRADLE / 'caches/modules-2/files-2.1'
SDK = Path(os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
           or Path.home() / ('Library/Android/sdk' if sys.platform == 'darwin' else 'Android/Sdk'))
ANDROID = SDK / 'sources/android-35'
EXCERPT = re.compile(
    r'^\*\*源码 · ([^\n]+?)\*\*\s+`(\w+)!([^:`\n]+):(\d+)-(\d+)`\n\n'
    r'```(java|kotlin)\n// 导读：[^\n]+\n(.*?)\n```$', re.M | re.S)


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
    for folder in ('exercises', 'answers'):
        files = {p.name for p in (ROOT / folder).glob('*.md')}
        require(files == expected, f'{folder} 与讲义不匹配：{files ^ expected}')
    for i, lesson in enumerate(lessons, 1):
        name, md = lesson.name, read(lesson)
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
            for link in re.findall(r'\]\(([^)]+)\)', md):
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
        require(file.endswith('.kt' if lang == 'kotlin' else '.java'), f'{ref} 语言与文件不符')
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
