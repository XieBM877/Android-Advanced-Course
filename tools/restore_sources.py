"""Report missing course sources. Download only when --download is explicitly supplied."""

import argparse
import base64
import hashlib
import subprocess
from pathlib import Path
from urllib.parse import quote

from study import ROOT, SOURCES, UPSTREAM, source_jar


DEST = ROOT / '.sources'
CENTRAL = 'https://repo.maven.apache.org/maven2/'
GOOGLE = 'https://dl.google.com/dl/android/maven2/'


def artifacts(include_runtime):
    for key, (coord, digest) in SOURCES.items():
        if key in UPSTREAM:
            repo = UPSTREAM[key]
            for name, sha in repo['files'].items():
                if repo['project'].startswith('openjdk/'):
                    url = f"https://raw.githubusercontent.com/{repo['project']}/{repo['commit']}/{quote(name)}"
                    encoded = False
                else:
                    url = (f"https://android.googlesource.com/{repo['project']}/+/"
                           f"{repo['commit']}/{quote(name)}?format=TEXT")
                    encoded = True
                yield Path('upstream') / key / name, sha, url, encoded
        elif digest:
            try:
                source_jar(key)
                continue
            except ValueError:
                pass
            group, module, version = coord.split(':')
            base = GOOGLE if group.startswith('androidx.') else CENTRAL
            name = f'{module}-{version}-sources.jar'
            url = f"{base}{group.replace('.', '/')}/{module}/{version}/{name}"
            yield Path(name), digest, url, False
    if include_runtime:
        yield (Path('retrofit-3.0.0.jar'), '69c6a2d3451b6df9549a93fab744094ebf07a4b0ce4f453d6c8f575ef0fec9a1',
               CENTRAL + 'com/squareup/retrofit2/retrofit/3.0.0/retrofit-3.0.0.jar', False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true', help='下载缺失项，不覆盖已有文件')
    parser.add_argument('--retrofit-lab', action='store_true', help='另检查 Retrofit 实验所需的二进制 JAR')
    args = parser.parse_args()
    missing = 0
    for name, digest, url, encoded in artifacts(args.retrofit_lab):
        path = DEST / name
        if not path.resolve().is_relative_to(DEST.resolve()):
            raise SystemExit(f'路径超出 .sources：{name}')
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise SystemExit(f'校验冲突，未覆盖 {name}')
            continue
        missing += 1
        print(name, url)
        if args.download:
            data = subprocess.check_output(['curl', '--proto', '=https', '--retry', '2',
                                            '--max-time', '90', '-fsSL', url])
            if encoded:
                data = base64.b64decode(data)
            if hashlib.sha256(data).hexdigest() != digest:
                raise SystemExit(f'SHA-256 不匹配，未写入 {name}')
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(data)
    print('已补齐' if args.download else '缺少', missing, '项。SDK 35 和实验的 Gradle 依赖需另行准备。')


if __name__ == '__main__':
    main()
