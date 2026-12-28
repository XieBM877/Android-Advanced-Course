"""Compile independent JVM experiments using the local JDK and Gradle cache, offline."""

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get('GRADLE_USER_HOME', Path.home() / '.gradle')) / 'caches/modules-2/files-2.1'
KOTLIN = 'org.jetbrains.kotlin'
COROUTINES = 'org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm'
RUNTIME = [f'{KOTLIN}:kotlin-stdlib:2.1.10', f'{COROUTINES}:1.10.2',
           'com.squareup.okhttp3:okhttp:4.10.0', 'com.squareup.okio:okio-jvm:3.0.0']
COMPILER = [f'{KOTLIN}:kotlin-{name}:2.1.10' for name in
            ('compiler-embeddable', 'stdlib', 'script-runtime', 'daemon-embeddable')]
COMPILER += [f'{KOTLIN}:kotlin-reflect:1.6.10', 'org.jetbrains.intellij.deps:trove4j:1.0.20200330',
             f'{COROUTINES}:1.6.4', 'org.jetbrains:annotations:13.0']


def classpath(coords):
    jars = []
    for coord in coords:
        group, module, version = coord.split(':')
        filename = f'{module}-{version}.jar'
        path = next((CACHE / group / module / version).glob('*/' + filename), None)
        if not path:
            sys.exit(f'Gradle 缓存缺少 {coord}，见 labs/README.md。')
        jars.append(str(path))
    return os.pathsep.join(jars)


def run(*cmd):
    subprocess.run(cmd, cwd=HERE, check=True, timeout=90)


def compile_kt(out, runtime, *files):
    run('java', '-cp', classpath(COMPILER), 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',
        '-no-stdlib', '-no-reflect', '-jvm-target', '17', '-classpath', runtime, '-d', out, *files)


def inspect_abi(out):
    for cls in ('ApiShape', 'AbiLabKt'):
        bytecode = subprocess.check_output(['javap', '-cp', out, '-v', '-p', cls], text=True)
        required = ('Signature:', 'Continuation') if cls == 'ApiShape' else ('tableswitch', 'throwOnFailure')
        if not all(token in bytecode for token in required):
            sys.exit(f'{cls} 字节码形状与预期不一致')
        if target == 'abi':
            print(bytecode)
    print('36 OK  javap 核对泛型签名与挂起恢复状态机', flush=True)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('target', nargs='?', default='all', choices=('java', 'kotlin', 'abi', 'retrofit', 'all'))
target = parser.parse_args().target
with tempfile.TemporaryDirectory(prefix='source-lab-') as out:
    if target in ('java', 'all'):
        run('javac', '-encoding', 'UTF-8', '--release', '17', '-d', out, 'JavaLab.java')
        run('java', '-cp', out, 'JavaLab')
    if target in ('kotlin', 'abi', 'all'):
        runtime = classpath(RUNTIME)
        bridge = (HERE / 'FeedBridge.kt').read_text(encoding='utf-8').split('\n\n', 1)[1]
        lesson = (HERE.parent / 'lessons/32-feed.md').read_text(encoding='utf-8')
        if '```kotlin\n' + bridge + '```' not in lesson:
            sys.exit('第 32 课桥接示例与 labs/FeedBridge.kt 不一致。')
        compile_kt(out, runtime, 'KotlinLab.kt', 'FeedBridge.kt', 'AbiLab.kt')
        inspect_abi(out)
        if target != 'abi':
            run('java', '-cp', out + os.pathsep + runtime, 'KotlinLabKt')
    if target in ('retrofit', 'all'):
        jar = HERE.parent / '.sources/retrofit-3.0.0.jar'
        if not jar.exists() or hashlib.sha256(jar.read_bytes()).hexdigest() != '69c6a2d3451b6df9549a93fab744094ebf07a4b0ce4f453d6c8f575ef0fec9a1':
            sys.exit('需要匹配的 .sources/retrofit-3.0.0.jar，见 labs/README.md')
        runtime = classpath(RUNTIME[:2] + ['com.squareup.okhttp3:okhttp:4.12.0',
                                           'com.squareup.okio:okio-jvm:3.9.0']) + os.pathsep + str(jar)
        compile_kt(out, runtime, 'RetrofitLab.kt')
        run('java', '-cp', out + os.pathsep + runtime, 'RetrofitLabKt')
