"""Compile independent JVM experiments using the local JDK and Gradle cache, offline."""

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile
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
        if cls == 'ApiShape':
            method = bytecode.split(' users(', 1)[1].split('\n}', 1)[0]
            valid = 'Signature:' in method and 'Continuation<? super java.util.List<java.lang.String>>' in method
        else:
            direct, resumed = bytecode.split(' direct(', 1)[1].split(' keepAcrossPause(', 1)
            valid = 'tableswitch' not in direct and all(x in resumed for x in ('tableswitch', 'throwOnFailure', 'label:I'))
        if not valid:
            sys.exit(f'{cls} 字节码形状与预期不一致')
        if target == 'abi':
            print(bytecode)
    print('36 OK  javap 核对泛型签名与挂起恢复状态机', flush=True)


def lifecycle_lab(out):
    # Use the AndroidX classes from official AARs without depending on transformed Gradle JAR names.
    jars = [classpath(RUNTIME[:2] + ['androidx.arch.core:core-common:2.2.0',
            'androidx.lifecycle:lifecycle-common-jvm:2.8.7', 'androidx.annotation:annotation-jvm:1.9.1'])]
    for group, module, version in [('androidx.arch.core', 'core-runtime', '2.2.0'),
            ('androidx.lifecycle', 'lifecycle-runtime-android', '2.8.7'),
            ('androidx.lifecycle', 'lifecycle-livedata-core', '2.8.7')]:
        archive = next((CACHE / group / module / version).glob('*/*.aar'), None)
        if archive is None:
            sys.exit(f'Gradle 缓存缺少 {module}:{version} AAR，见 labs/README.md。')
        jar = Path(out) / f'{module}.jar'
        with zipfile.ZipFile(archive) as z:
            jar.write_bytes(z.read('classes.jar'))
        jars.append(str(jar))
    runtime = os.pathsep.join(jars)
    run('javac', '-encoding', 'UTF-8', '--release', '17', '-cp', runtime, '-d', out, 'LifecycleLab.java')
    run('java', '-cp', out + os.pathsep + runtime, 'LifecycleLab')


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('target', nargs='?', default='all', choices=('java', 'hashmap', 'kotlin', 'abi', 'retrofit', 'lifecycle', 'all'))
target = parser.parse_args().target
with tempfile.TemporaryDirectory(prefix='source-lab-') as out:
    if target in ('hashmap', 'java', 'all'):
        run('javac', '-encoding', 'UTF-8', '--release', '17', '-d', out, 'HashMapLab.java')
        # Read-only inspection of java.util in this standalone JVM; no third-party jars.
        run('java', '--add-opens=java.base/java.util=ALL-UNNAMED', '-cp', out, 'HashMapLab')
    if target in ('java', 'all'):
        run('javac', '-encoding', 'UTF-8', '--release', '17', '-d', out, 'JavaLab.java')
        run('java', '-cp', out, 'JavaLab')
    if target in ('lifecycle', 'all'):
        lifecycle_lab(out)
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
