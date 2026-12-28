# 源码出处与版本锁定

[入口](README.md) · [阅读顺序](ROADMAP.md) · [原则辨析](DESIGN.md)

这里锁的是**精读样本**，不是“最新版本”或可直接复制的 Gradle 依赖组合。Android 的 `java.*` 取自 SDK 中附带的 libcore，JVM 实验验证可观察行为，不证明桌面 JDK 内部逐行相同。应用进程代码不能代替完整的 AOSP system_server 或 native 实现；SDK 中缺少的生成代码不会伪装成原文。导航和 Fragment、不同 AndroidX 库、Kotlin 编译器和运行库各有独立发布节奏。

**第 01 课的三份 HashMap.java**：`a` 是 Android SDK 35 rev 1 主线；`jdk7` 和 `jdk8` 是 OpenJDK 官方仓库 `jdk7u80-b15` 与 `jdk8u402-b06` 对应提交。它们共用类名但文件、行号和辅助方法不同。`labs/HashMapLab.java` 使用本机 JDK 观察现代实现，最后的 7u 成环实验是可控指针模型，并非在老 JVM 上运行并发压力测试。

## 核对一个片段

例如 `a!android/os/Handler.java:98-109` 表示下表 `a` 的源码根目录、相对路径、从 1 开始且包含两端的行号。若是 `ok!` 等标识，路径是对应 ZIP/JAR 内部路径。每块 `// 导读：` 是本仓库增加的中文注释；其下是连续原文，只统一公共缩进和末尾空白。原作者英文注释保留。没有“源码 · 版本”标签的代码为教学示例、示意或调用链，不是官方逐行原文。调用链省略了无关中间层，`→` 表示推进，`⇢` 特别提醒调度、跨进程或等待边界，不等于完整 stack trace。

```bash
python3 tools/study.py check          # 不需要 SDK；核对相对链接、题目与解析标题、摘录结构、版本和来源索引
python3 tools/study.py show 08 -C 6   # 查看第 08 课原文件上下各 6 行，> 是讲义选中的行
python3 tools/study.py verify         # 先查结构，再逐段对照原文件和归档 SHA-256
```

SDK 按 `ANDROID_HOME`、`ANDROID_SDK_ROOT`、系统默认目录的顺序查找 `sources/android-35`，要求 `source.properties` 的 `Pkg.Revision=1`。SDK Manager 组件名称为 `sources;android-35`，同 API 的另一修订版可能移动行号。库优先查根目录 `.sources/`，再查 `GRADLE_USER_HOME`（默认 `~/.gradle`）的 `caches/modules-2/files-2.1`。缺包时可取下表中对应官方仓库的 `-sources.jar`，保持文件名放入 `.sources/`。**`.sources/` 被 Git 忽略**。`study.py` 不联网，不改 SDK 或 Gradle 缓存。

[校验清单](tools/sources.json) 保存 Maven 坐标与归档 SHA-256；Android SDK 用修订号与实际片段比对。若校验失败先核对 artifact、出错行上下文和 source set；不要直接把行号改到能通过。`commonMain`、`jvmMain`、`androidMain` 可能分别存放公共逻辑和平台实现，遇到 `expect` 要继续找 `actual`。

## Android 17 与 Linux 的边界

2026-12-28 核对公开平台分支，采用 `android17-qpr2-release`，Android Common Kernel 独立选 `android17-6.18`。每个仓库取固定 commit，不使用滚动链接冒充可复现版本。第 40 课的 `Android.bp`、`cp1a` 构建选择示例、`PlatformCompat`、`ActivityThread` 和 `CombinedDeliMessageQueue` 展示不同层的决策。**不能只根据系统大版本断言任意设备实际选中哪个实现**。不同 release 配置可能继承和覆盖；内核也不是由应用 targetSdk 决定。第 09 课的 API 35 对照组不与新实现混用行号。

[源码文件锁](tools/upstream.json) 记录 AOSP 和 OpenJDK 各仓库全长 commit 和每个文件的 SHA-256。`base` 与 `z` 只是同一 frameworks/base commit 在本地的两个文件组，`linux` 指 Android Common Kernel，并非当前 macOS 系统内核。若从 Git 重新拉取，在仓库根目录执行：

```bash
python3 tools/restore_sources.py                # 默认只列出缺失的源码，绝不自动下载
python3 tools/restore_sources.py --download     # 自选：用 curl 下载、校验并写 .sources/，拒绝覆盖
python3 tools/study.py verify
```

以上不安装 SDK、JDK、Gradle 或编译器；实验的二进制依赖另见 [labs/README.md](labs/README.md)。源码归档放在 `.sources/`，AOSP 和 OpenJDK 单文件放在 `.sources/upstream/标识/仓库内路径`。若手动下载，Gitiles 的 `?format=TEXT` 结果要先做 Base64 解码；OpenJDK 的 GitHub Raw 是原始文件，不做解码。两者均核验摘要。下面版本表的仓库链接指向 commit，署名表的单文件链接直达源文件。

## 从哪一份源码读

| 标识 | 读取版本 | 课号 | 原始来源 |
|---|---|---|---|
| `a` | `Android SDK Sources · API 35 rev 1` | 01、02、03、08、09、10、11、12、13、14、33、34、35、40、59、64 | 本地 SDK Manager → Sources for Android 35 |
| `jdk7` | `OpenJDK 7u80-b15 @ 9fb52579b13d` | 01 | [openjdk/jdk7u](https://github.com/openjdk/jdk7u/commit/9fb52579b13d1026507dffaca1a8657fc79d18d9) |
| `jdk8` | `OpenJDK 8u402-b06 @ d4b472ff9378` | 01 | [openjdk/jdk8u](https://github.com/openjdk/jdk8u/commit/d4b472ff937883b62f26a39c9ddf72f07f9dfff8) |
| `kt` | `org.jetbrains.kotlin:kotlin-stdlib:2.1.10` | 04、05、36 | [sources.jar](https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/2.1.10/kotlin-stdlib-2.1.10-sources.jar) |
| `co` | `org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm:1.10.2` | 06、07、32、37、38 | [sources.jar](https://repo.maven.apache.org/maven2/org/jetbrains/kotlinx/kotlinx-coroutines-core-jvm/1.10.2/kotlinx-coroutines-core-jvm-1.10.2-sources.jar) |
| `ok` | `com.squareup.okhttp3:okhttp:4.10.0` | 15、16、17、18、32、49、50 | [sources.jar](https://repo.maven.apache.org/maven2/com/squareup/okhttp3/okhttp/4.10.0/okhttp-4.10.0-sources.jar) |
| `lc` | `androidx.lifecycle:lifecycle-runtime-android:2.8.7` | 19 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-runtime-android/2.8.7/lifecycle-runtime-android-2.8.7-sources.jar) |
| `ac` | `androidx.activity:activity:1.9.3` | 20、22、52 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/activity/activity/1.9.3/activity-1.9.3-sources.jar) |
| `vm` | `androidx.lifecycle:lifecycle-viewmodel-android:2.8.7` | 20 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-viewmodel-android/2.8.7/lifecycle-viewmodel-android-2.8.7-sources.jar) |
| `sv` | `androidx.lifecycle:lifecycle-viewmodel-savedstate:2.8.7` | 20 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-viewmodel-savedstate/2.8.7/lifecycle-viewmodel-savedstate-2.8.7-sources.jar) |
| `ld` | `androidx.lifecycle:lifecycle-livedata-core:2.8.7` | 21 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-livedata-core/2.8.7/lifecycle-livedata-core-2.8.7-sources.jar) |
| `fr` | `androidx.fragment:fragment:1.5.4` | 22 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/fragment/fragment/1.5.4/fragment-1.5.4-sources.jar) |
| `nav` | `androidx.navigation:navigation-runtime:2.8.9` | 23 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/navigation/navigation-runtime/2.8.9/navigation-runtime-2.8.9-sources.jar) |
| `nc` | `androidx.navigation:navigation-common:2.8.9` | 23 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/navigation/navigation-common/2.8.9/navigation-common-2.8.9-sources.jar) |
| `rv` | `androidx.recyclerview:recyclerview:1.3.0` | 24 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/recyclerview/recyclerview/1.3.0/recyclerview-1.3.0-sources.jar) |
| `room` | `androidx.room:room-runtime-android:2.7.2` | 25、32、56、64 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/room/room-runtime-android/2.7.2/room-runtime-android-2.7.2-sources.jar) |
| `ds` | `androidx.datastore:datastore-core-android:1.1.1` | 26 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/datastore/datastore-core-android/1.1.1/datastore-core-android-1.1.1-sources.jar) |
| `pg` | `androidx.paging:paging-common-android:3.3.2` | 27、57 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/paging/paging-common-android/3.3.2/paging-common-android-3.3.2-sources.jar) |
| `work` | `androidx.work:work-runtime:2.9.1` | 28、58、64 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/work/work-runtime/2.9.1/work-runtime-2.9.1-sources.jar) |
| `cmp` | `androidx.compose.runtime:runtime-android:1.7.5` | 29、30、54 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/compose/runtime/runtime-android/1.7.5/runtime-android-1.7.5-sources.jar) |
| `hilt` | `com.google.dagger:hilt-android:2.56.2` | 31 | [sources.jar](https://repo.maven.apache.org/maven2/com/google/dagger/hilt-android/2.56.2/hilt-android-2.56.2-sources.jar) |
| `rt` | `com.squareup.retrofit2:retrofit:3.0.0` | 36、46、47、48 | [sources.jar](https://repo.maven.apache.org/maven2/com/squareup/retrofit2/retrofit/3.0.0/retrofit-3.0.0-sources.jar) |
| `coandroid` | `org.jetbrains.kotlinx:kotlinx-coroutines-android:1.10.2` | 38 | [sources.jar](https://repo.maven.apache.org/maven2/org/jetbrains/kotlinx/kotlinx-coroutines-android/1.10.2/kotlinx-coroutines-android-1.10.2-sources.jar) |
| `base` | `android17-qpr2-release @ 008444ab4b0b` | 39、40、41、42、43、45 | [platform/frameworks/base](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/) |
| `utils` | `android17-qpr2-release @ f27a8b52f9bf` | 39 | [platform/system/core](https://android.googlesource.com/platform/system/core/+/f27a8b52f9bf2b6c185c244ea0d7373df6ecfd8a/) |
| `bionic` | `android17-qpr2-release @ 1e1721d77f01` | 39 | [platform/bionic](https://android.googlesource.com/platform/bionic/+/1e1721d77f0129d8c097bc7a745c65cece499ae1/) |
| `linux` | `android17-6.18 @ ec1328629824` | 39、44 | [kernel/common](https://android.googlesource.com/kernel/common/+/ec13286298246e7ad746b1265f91a7470855e948/) |
| `release` | `android17-qpr2-release @ 1dd4bb079b8d` | 40 | [platform/build/release](https://android.googlesource.com/platform/build/release/+/1dd4bb079b8d31788dded6bb16758b868944e225/) |
| `z` | `android17-qpr2-release @ 008444ab4b0b` | 42 | [platform/frameworks/base](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/) |
| `native` | `android17-qpr2-release @ 593e3052380a` | 44、45 | [platform/frameworks/native](https://android.googlesource.com/platform/frameworks/native/+/593e3052380a5890d9c5fcefcda1e7275f6a2c01/) |
| `io` | `com.squareup.okio:okio-jvm:3.0.0` | 49 | [sources.jar](https://repo.maven.apache.org/maven2/com/squareup/okio/okio-jvm/3.0.0/okio-jvm-3.0.0-sources.jar) |
| `ok5` | `com.squareup.okhttp3:okhttp-jvm:5.3.2` | 50 | [sources.jar](https://repo.maven.apache.org/maven2/com/squareup/okhttp3/okhttp-jvm/5.3.2/okhttp-jvm-5.3.2-sources.jar) |
| `st` | `androidx.startup:startup-runtime:1.1.1` | 51 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/startup/startup-runtime/1.1.1/startup-runtime-1.1.1-sources.jar) |
| `ap` | `androidx.appcompat:appcompat:1.7.0` | 51 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/appcompat/appcompat/1.7.0/appcompat-1.7.0-sources.jar) |
| `cx` | `androidx.core:core-ktx:1.15.0` | 51 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/core/core-ktx/1.15.0/core-ktx-1.15.0-sources.jar) |
| `ss` | `androidx.savedstate:savedstate:1.2.0` | 52 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/savedstate/savedstate/1.2.0/savedstate-1.2.0-sources.jar) |
| `lct` | `androidx.lifecycle:lifecycle-runtime-testing:2.8.7` | 52 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-runtime-testing/2.8.7/lifecycle-runtime-testing-2.8.7-sources.jar) |
| `vb` | `androidx.databinding:viewbinding:8.7.3` | 53 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/databinding/viewbinding/8.7.3/viewbinding-8.7.3-sources.jar) |
| `db` | `androidx.databinding:databinding-runtime:8.7.3` | 53 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/databinding/databinding-runtime/8.7.3/databinding-runtime-8.7.3-sources.jar) |
| `fd` | `androidx.compose.foundation:foundation-android:1.7.5` | 54 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/compose/foundation/foundation-android/1.7.5/foundation-android-1.7.5-sources.jar) |
| `ui` | `androidx.compose.ui:ui-android:1.7.5` | 54 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/compose/ui/ui-android/1.7.5/ui-android-1.7.5-sources.jar) |
| `nav3` | `androidx.navigation3:navigation3-runtime-android:1.0.0` | 55 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/navigation3/navigation3-runtime-android/1.0.0/navigation3-runtime-android-1.0.0-sources.jar) |
| `win` | `androidx.window:window:1.5.0` | 55 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/window/window/1.5.0/window-1.5.0-sources.jar) |
| `rm` | `androidx.room:room-testing-android:2.7.2` | 56 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/room/room-testing-android/2.7.2/room-testing-android-2.7.2-sources.jar) |
| `bm` | `androidx.benchmark:benchmark-macro:1.3.4` | 59 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/benchmark/benchmark-macro/1.3.4/benchmark-macro-1.3.4-sources.jar) |
| `cam` | `androidx.camera:camera-lifecycle:1.4.2` | 60 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/camera/camera-lifecycle/1.4.2/camera-lifecycle-1.4.2-sources.jar) |
| `media` | `androidx.media3:media3-exoplayer:1.1.0` | 61 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/media3/media3-exoplayer/1.1.0/media3-exoplayer-1.1.0-sources.jar) |
| `gl` | `androidx.glance:glance-appwidget:1.1.1` | 62 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/glance/glance-appwidget/1.1.1/glance-appwidget-1.1.1-sources.jar) |
| `wr` | `androidx.wear:wear:1.3.0` | 62 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/wear/wear/1.3.0/wear-1.3.0-sources.jar) |
| `car` | `androidx.car.app:app:1.4.0` | 63 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/car/app/app/1.4.0/app-1.4.0-sources.jar) |
| `tv` | `androidx.tv:tv-material:1.0.0` | 63 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/tv/tv-material/1.0.0/tv-material-1.0.0-sources.jar) |

## 使用时的边界

- 第 08–14 课以 API 35 SDK Java 文件为准；某些 hidden API 仅用于理解原理，不是业务推荐调用方式。真机需核对系统版本和厂商改动。
- 第 15–18 课读 Square `okhttp3` 4.10.0，不是 Android 系统的 `com.android.okhttp`，也不是对 5.x 行号的保证。第 31 课的 Factory 来自 Dagger/Hilt，不把它当作 AndroidX 发布物。
- 能逐行验证的是列出的短摘录；调用链讲解、手推反例、设计取舍和断点建议是围绕该代码作的解读。`verify` 不会启动 Android、验证全部外部链接、运行 Gradle 构建或证明业务推论。

## 原始文件与署名

以下按讲义实际使用的文件记录归属。摘录不改变原始代码的许可；Android Framework、AndroidX、JetBrains Kotlin/kotlinx.coroutines、Square OkHttp 与 Dagger/Hilt 相关摘录参见 [Apache License 2.0](licenses/Apache-2.0.txt)。SDK 中 `java.*` 文件按原头部的 [GPLv2 with Classpath Exception](licenses/GPL-2.0-with-classpath-exception.txt) 标识，部分并发文件另含 Doug Lea 和 JSR-166 专家组的原始说明。具体头部可直接在上述源文件核实。中文解读与实验代码不是上游项目的一部分。

Retrofit、Okio 等摘录亦保留上游归属；bionic 文件另见 [BSD 声明](licenses/bionic-sys-epoll.txt)。Linux `eventpoll.c` 为 GPL-2.0-or-later，`eventfd.c` 与 `binder.c` 为 GPL-2.0-only，见文件头及 [GPLv2 正文](licenses/GPL-2.0-with-classpath-exception.txt)，该文档尾部 Classpath Exception 不适用于 Linux。

| 位置 | 课号 | 原文件署名或来源 |
|---|---|---|
| `a!java/util/HashMap.java` | 01 | Copyright (c) 1997, 2023, Oracle and/or its affiliates. All rights reserved. |
| [`jdk7!jdk/src/share/classes/java/util/HashMap.java`](https://github.com/openjdk/jdk7u/blob/9fb52579b13d1026507dffaca1a8657fc79d18d9/jdk/src/share/classes/java/util/HashMap.java) | 01 | Copyright (c) 1997, 2010, Oracle and/or its affiliates. All rights reserved. GPLv2 with Classpath Exception |
| [`jdk8!jdk/src/share/classes/java/util/HashMap.java`](https://github.com/openjdk/jdk8u/blob/d4b472ff937883b62f26a39c9ddf72f07f9dfff8/jdk/src/share/classes/java/util/HashMap.java) | 01 | Copyright (c) 1997, 2021, Oracle and/or its affiliates. All rights reserved. GPLv2 with Classpath Exception |
| `a!java/lang/ThreadLocal.java` | 02 | Copyright (c) 1997, 2013, Oracle and/or its affiliates. All rights reserved. |
| `a!android/os/Looper.java` | 02、08 | Copyright (C) 2006 The Android Open Source Project |
| `a!java/util/concurrent/ThreadPoolExecutor.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/AbstractExecutorService.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/FutureTask.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `kt!commonMain/kotlin/util/Standard.kt` | 04 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/util/LazyJVM.kt` | 04 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/coroutines/SafeContinuationJvm.kt` | 05 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/coroutines/jvm/internal/ContinuationImpl.kt` | 05、36 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `co!commonMain/JobSupport.kt` | 06 | JetBrains / kotlinx.coroutines |
| `co!commonMain/Supervisor.kt` | 06 | JetBrains / kotlinx.coroutines |
| `co!commonMain/flow/Builders.kt` | 07 | JetBrains / kotlinx.coroutines |
| `co!commonMain/flow/StateFlow.kt` | 07 | JetBrains / kotlinx.coroutines |
| `a!android/os/Handler.java` | 08、10 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/view/ViewRootImpl.java` | 09、12 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/os/MessageQueue.java` | 08、09、40 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/view/Choreographer.java` | 09 | Copyright (C) 2011 The Android Open Source Project |
| `a!android/os/Binder.java` | 10 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/os/BinderProxy.java` | 10 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/app/ActivityThread.java` | 11、14 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/app/ClientTransactionHandler.java` | 11 | Copyright 2017 The Android Open Source Project |
| `a!android/view/ViewGroup.java` | 13 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/content/BroadcastReceiver.java` | 14 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/content/ContentProvider.java` | 14 | Copyright (C) 2006 The Android Open Source Project |
| `ok!okhttp3/internal/connection/RealCall.kt` | 15、16、18、32 | Copyright (C) 2014 Square, Inc. |
| `ok!okhttp3/Dispatcher.kt` | 15 | Copyright (C) 2013 Square, Inc. |
| `ok!okhttp3/internal/http/RealInterceptorChain.kt` | 16 | Copyright (C) 2016 Square, Inc. |
| `ok!okhttp3/internal/http/RetryAndFollowUpInterceptor.kt` | 17 | Copyright (C) 2016 Square, Inc. |
| `ok!okhttp3/internal/cache/CacheInterceptor.kt` | 17 | The Apache Software Foundation (ASF) / Square OkHttp |
| `ok!okhttp3/internal/connection/RealConnectionPool.kt` | 18 | The Apache Software Foundation (ASF) / Square OkHttp |
| `ok!okhttp3/internal/connection/RealConnection.kt` | 18、49 | The Apache Software Foundation (ASF) / Square OkHttp |
| `ok!okhttp3/ResponseBody.kt` | 18 | Copyright (C) 2014 Square, Inc. |
| `lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt` | 19 | Copyright (C) 2017 The Android Open Source Project |
| `lc!commonMain/androidx/lifecycle/RepeatOnLifecycle.kt` | 19 | Copyright 2021 The Android Open Source Project |
| `ac!androidx/activity/ComponentActivity.kt` | 20 | Copyright 2018 The Android Open Source Project |
| `vm!commonMain/androidx/lifecycle/viewmodel/internal/ViewModelProviderImpl.kt` | 20 | Copyright 2024 The Android Open Source Project |
| `sv!androidx/lifecycle/SavedStateHandleSupport.kt` | 20 | Copyright 2021 The Android Open Source Project |
| `ld!androidx/lifecycle/LiveData.java` | 21 | Copyright (C) 2017 The Android Open Source Project |
| `fr!androidx/fragment/app/Fragment.java` | 22 | Copyright 2018 The Android Open Source Project |
| `fr!androidx/fragment/app/FragmentStateManager.java` | 22 | Copyright 2019 The Android Open Source Project |
| `ac!androidx/activity/result/ActivityResultRegistry.kt` | 22、52 | Copyright (C) 2020 The Android Open Source Project |
| `nav!androidx/navigation/NavController.kt` | 23 | Copyright (C) 2017 The Android Open Source Project |
| `nc!androidx/navigation/NavBackStackEntry.kt` | 23 | Copyright 2019 The Android Open Source Project |
| `rv!androidx/recyclerview/widget/RecyclerView.java` | 24 | Copyright 2018 The Android Open Source Project |
| `rv!androidx/recyclerview/widget/AsyncListDiffer.java` | 24 | Copyright 2018 The Android Open Source Project |
| `room!commonMain/androidx/room/coroutines/FlowBuilder.kt` | 25、32 | Copyright 2024 The Android Open Source Project |
| `room!commonMain/androidx/room/util/DBUtil.kt` | 25、64 | Copyright 2023 The Android Open Source Project |
| `room!commonMain/androidx/room/InvalidationTracker.kt` | 25 | Copyright 2024 The Android Open Source Project |
| `ds!commonMain/androidx/datastore/core/DataStoreImpl.kt` | 26 | Copyright 2023 The Android Open Source Project |
| `pg!commonMain/androidx/paging/PageFetcher.kt` | 27 | Copyright 2019 The Android Open Source Project |
| `pg!commonMain/androidx/paging/PageFetcherSnapshot.kt` | 27 | Copyright 2019 The Android Open Source Project |
| `work!androidx/work/impl/utils/EnqueueRunnable.java` | 28、58、64 | Copyright 2018 The Android Open Source Project |
| `work!androidx/work/impl/WorkerWrapper.java` | 28、58、64 | Copyright 2017 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/SnapshotState.kt` | 29、30 | Copyright 2019 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Composition.kt` | 29 | Copyright 2019 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Effects.kt` | 30 | Copyright 2020 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Composables.kt` | 30、54 | Copyright 2019 The Android Open Source Project |
| `hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java` | 31 | Copyright (C) 2020 The Dagger Authors. |
| `hilt!dagger/hilt/android/internal/managers/ActivityComponentManager.java` | 31 | Copyright (C) 2019 The Dagger Authors. |
| `co!commonMain/CancellableContinuation.kt` | 32 | JetBrains / kotlinx.coroutines |
| `a!java/util/concurrent/ConcurrentHashMap.java` | 33、34、64 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/locks/ReentrantLock.java` | 35 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/locks/AbstractQueuedSynchronizer.java` | 35 | OpenJDK / JSR-166，见原文件头 |
| `rt!retrofit2/HttpServiceMethod.java` | 36、46、48 | Copyright (C) 2015 Square, Inc. |
| `co!commonMain/flow/SharedFlow.kt` | 37 | JetBrains / kotlinx.coroutines |
| `co!commonMain/channels/BufferedChannel.kt` | 37 | JetBrains / kotlinx.coroutines |
| `co!commonMain/Builders.common.kt` | 38 | JetBrains / kotlinx.coroutines |
| `coandroid!HandlerDispatcher.kt` | 38 | JetBrains / kotlinx.coroutines |
| [`base!core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/os/CombinedDeliMessageQueue/MessageQueue.java) | 39、40、41 | Copyright (C) 2025 The Android Open Source Project |
| [`base!core/jni/android_os_MessageQueue.cpp`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/jni/android_os_MessageQueue.cpp) | 39 | Copyright (C) 2010 The Android Open Source Project |
| [`utils!libutils/Looper.cpp`](https://android.googlesource.com/platform/system/core/+/f27a8b52f9bf2b6c185c244ea0d7373df6ecfd8a/libutils/Looper.cpp) | 39 | Copyright 2010 The Android Open Source Project |
| [`bionic!libc/bionic/sys_epoll.cpp`](https://android.googlesource.com/platform/bionic/+/1e1721d77f0129d8c097bc7a745c65cece499ae1/libc/bionic/sys_epoll.cpp) | 39 | Copyright (C) 2013 The Android Open Source Project |
| [`linux!fs/eventpoll.c`](https://android.googlesource.com/kernel/common/+/ec13286298246e7ad746b1265f91a7470855e948/fs/eventpoll.c) | 39 | Copyright (C) 2001,...,2009 Davide Libenzi |
| [`linux!fs/eventfd.c`](https://android.googlesource.com/kernel/common/+/ec13286298246e7ad746b1265f91a7470855e948/fs/eventfd.c) | 39 | Copyright (C) 2007 Davide Libenzi <davidel@xmailserver.org> |
| [`base!core/java/Android.bp`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/Android.bp) | 40 | AOSP / AndroidX，见源文件 |
| [`release!flag_values/cp1a/RELEASE_PACKAGE_MESSAGEQUEUE_IMPLEMENTATION.textproto`](https://android.googlesource.com/platform/build/release/+/1dd4bb079b8d31788dded6bb16758b868944e225/flag_values/cp1a/RELEASE_PACKAGE_MESSAGEQUEUE_IMPLEMENTATION.textproto) | 40 | AOSP / AndroidX，见源文件 |
| [`base!services/core/java/com/android/server/compat/PlatformCompat.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/compat/PlatformCompat.java) | 40 | Copyright (C) 2019 The Android Open Source Project |
| [`base!core/java/android/app/ActivityThread.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/app/ActivityThread.java) | 40、42 | Copyright (C) 2006 The Android Open Source Project |
| [`base!core/java/android/os/MessageStack.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/os/MessageStack.java) | 40 | Copyright (C) 2025 The Android Open Source Project |
| [`base!core/java/android/os/MessageHeap.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/os/MessageHeap.java) | 40 | Copyright (C) 2025 The Android Open Source Project |
| [`base!core/java/android/os/Message.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/os/Message.java) | 40 | Copyright (C) 2006 The Android Open Source Project |
| [`base!core/java/android/os/WaitState.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/android/os/WaitState.java) | 41 | Copyright (C) 2025 The Android Open Source Project |
| [`base!services/core/java/com/android/server/am/AnrHelper.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/am/AnrHelper.java) | 41、45 | Copyright (C) 2020 The Android Open Source Project |
| [`base!services/core/java/com/android/server/am/ProcessList.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/am/ProcessList.java) | 42 | Copyright (C) 2011 The Android Open Source Project |
| [`z!core/java/com/android/internal/os/ZygoteConnection.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/core/java/com/android/internal/os/ZygoteConnection.java) | 42 | Copyright (C) 2007 The Android Open Source Project |
| [`z!services/core/java/com/android/server/am/ActivityManagerService.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/am/ActivityManagerService.java) | 42 | Copyright (C) 2006-2008 The Android Open Source Project |
| [`base!services/core/java/com/android/server/wm/ActivityTaskSupervisor.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/wm/ActivityTaskSupervisor.java) | 43 | Copyright (C) 2013 The Android Open Source Project |
| [`base!services/core/java/com/android/server/wm/WindowManagerService.java`](https://android.googlesource.com/platform/frameworks/base/+/008444ab4b0b846a884dcbe6de97d8d5cd4e7451/services/core/java/com/android/server/wm/WindowManagerService.java) | 43 | Copyright (C) 2007 The Android Open Source Project |
| [`native!libs/binder/IPCThreadState.cpp`](https://android.googlesource.com/platform/frameworks/native/+/593e3052380a5890d9c5fcefcda1e7275f6a2c01/libs/binder/IPCThreadState.cpp) | 44 | Copyright (C) 2005 The Android Open Source Project |
| [`linux!drivers/android/binder.c`](https://android.googlesource.com/kernel/common/+/ec13286298246e7ad746b1265f91a7470855e948/drivers/android/binder.c) | 44 | Copyright (C) 2007-2008 Google, Inc. |
| [`native!services/inputflinger/dispatcher/InputDispatcher.cpp`](https://android.googlesource.com/platform/frameworks/native/+/593e3052380a5890d9c5fcefcda1e7275f6a2c01/services/inputflinger/dispatcher/InputDispatcher.cpp) | 45 | Copyright (C) 2010 The Android Open Source Project |
| [`native!services/surfaceflinger/SurfaceFlinger.cpp`](https://android.googlesource.com/platform/frameworks/native/+/593e3052380a5890d9c5fcefcda1e7275f6a2c01/services/surfaceflinger/SurfaceFlinger.cpp) | 45 | Copyright (C) 2007 The Android Open Source Project |
| `rt!retrofit2/Retrofit.java` | 46、47 | Copyright (C) 2012 Square, Inc. |
| `rt!retrofit2/ServiceMethod.java` | 46 | Copyright (C) 2015 Square, Inc. |
| `rt!retrofit2/RequestFactory.java` | 47、48 | Copyright (C) 2015 Square, Inc. |
| `rt!retrofit2/ParameterHandler.java` | 47 | Copyright (C) 2015 Square, Inc. |
| `rt!retrofit2/OkHttpCall.java` | 47 | Copyright (C) 2015 Square, Inc. |
| `rt!retrofit2/DefaultCallAdapterFactory.java` | 48 | Copyright (C) 2015 Square, Inc. |
| `rt!retrofit2/KotlinExtensions.kt` | 48 | Copyright (C) 2018 Square, Inc. |
| `ok!okhttp3/internal/connection/RouteSelector.kt` | 49 | Copyright (C) 2012 Square, Inc. |
| `io!commonMain/okio/internal/-RealBufferedSource.kt` | 49 | Copyright (C) 2019 Square, Inc. |
| `ok5!commonJvmAndroid/okhttp3/internal/connection/FastFallbackExchangeFinder.kt` | 50 | Copyright (C) 2022 Square, Inc. |
| `ok!okhttp3/internal/connection/ExchangeFinder.kt` | 50 | Copyright (C) 2015 Square, Inc. |
| `ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Stream.kt` | 50 | Copyright (C) 2011 The Android Open Source Project |
| `ok5!commonJvmAndroid/okhttp3/internal/http2/Http2Connection.kt` | 50 | Copyright (C) 2011 The Android Open Source Project |
| `st!androidx/startup/AppInitializer.java` | 51 | Copyright 2020 The Android Open Source Project |
| `ap!androidx/appcompat/app/AppCompatDelegateImpl.java` | 51 | Copyright (C) 2013 The Android Open Source Project |
| `cx!androidx/core/view/View.kt` | 51 | Copyright (C) 2017 The Android Open Source Project |
| `ss!androidx/savedstate/SavedStateRegistry.kt` | 52 | Copyright 2019 The Android Open Source Project |
| `lct!androidx/lifecycle/testing/TestLifecycleOwner.kt` | 52 | Copyright 2020 The Android Open Source Project |
| `vb!androidx/viewbinding/ViewBindings.java` | 53 | Copyright (C) 2021 The Android Open Source Project |
| `db!androidx/databinding/ViewDataBinding.java` | 53 | Copyright (C) 2014 The Android Open Source Project |
| `fd!commonMain/androidx/compose/foundation/lazy/LazyListItemProvider.kt` | 54 | Copyright 2021 The Android Open Source Project |
| `fd!commonMain/androidx/compose/foundation/lazy/LazyListMeasure.kt` | 54 | Copyright 2020 The Android Open Source Project |
| `ui!commonMain/androidx/compose/ui/node/LayoutNodeLayoutDelegate.kt` | 54 | Copyright 2020 The Android Open Source Project |
| `nav3!androidMain/androidx/navigation3/runtime/RememberNavBackStack.android.kt` | 55 | Copyright 2025 The Android Open Source Project |
| `nav3!commonMain/androidx/navigation3/runtime/NavEntry.kt` | 55 | Copyright 2024 The Android Open Source Project |
| `win!androidx/window/layout/WindowInfoTrackerImpl.kt` | 55 | Copyright 2021 The Android Open Source Project |
| `room!commonMain/androidx/room/RoomConnectionManager.kt` | 56 | Copyright 2023 The Android Open Source Project |
| `rm!androidMain/androidx/room/testing/MigrationTestHelper.android.kt` | 56 | Copyright (C) 2017 The Android Open Source Project |
| `pg!commonMain/androidx/paging/RemoteMediatorAccessor.kt` | 57 | Copyright 2020 The Android Open Source Project |
| `bm!androidx/benchmark/macro/Macrobenchmark.kt` | 59 | Copyright 2021 The Android Open Source Project |
| `a!java/lang/ref/ReferenceQueue.java` | 59 | Copyright (C) 2014 The Android Open Source Project |
| `cam!androidx/camera/lifecycle/LifecycleCameraRepository.java` | 60 | Copyright 2020 The Android Open Source Project |
| `media!androidx/media3/exoplayer/PlaybackInfo.java` | 61 | Copyright (C) 2017 The Android Open Source Project |
| `media!androidx/media3/exoplayer/ExoPlayerImpl.java` | 61 | Copyright (C) 2016 The Android Open Source Project |
| `media!androidx/media3/exoplayer/ExoPlayerImplInternal.java` | 61 | Copyright (C) 2016 The Android Open Source Project |
| `gl!androidx/glance/appwidget/GlanceAppWidget.kt` | 62 | Copyright 2021 The Android Open Source Project |
| `wr!androidx/wear/ambient/AmbientLifecycleObserverImpl.kt` | 62 | Copyright 2022 The Android Open Source Project |
| `car!androidx/car/app/Screen.java` | 63 | Copyright 2020 The Android Open Source Project |
| `tv!androidx/tv/material3/Surface.kt` | 63 | Copyright 2023 The Android Open Source Project |
| `a!android/app/Instrumentation.java` | 11 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/os/Messenger.java` | 10 | Copyright (C) 2006 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Recomposer.kt` | 29 | Copyright 2020 The Android Open Source Project |
| `room!commonMain/androidx/room/util/MigrationUtil.kt` | 56 | Copyright 2023 The Android Open Source Project |
| `rt!retrofit2/Utils.java` | 36 | Copyright (C) 2008 Google Inc. |
| `vm!commonMain/androidx/lifecycle/ViewModelStore.kt` | 20 | Copyright (C) 2017 The Android Open Source Project |
| `work!androidx/work/impl/model/WorkSpec.kt` | 28 | Copyright (C) 2017 The Android Open Source Project |
