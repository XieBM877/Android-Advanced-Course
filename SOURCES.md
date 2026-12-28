# 源码出处与版本锁定

[入口](README.md) · [阅读顺序](ROADMAP.md) · [原则辨析](DESIGN.md)

这里锁的是**精读样本**，不是“最新版本”或可直接复制的 Gradle 依赖组合。Android 的 `java.*` 取自 SDK 中附带的 libcore，JVM 实验验证可观察行为，不证明桌面 JDK 内部逐行相同。应用进程代码不能代替完整的 AOSP system_server 或 native 实现；SDK 中缺少的生成代码不会伪装成原文。导航和 Fragment、不同 AndroidX 库、Kotlin 编译器和运行库各有独立发布节奏。

## 核对一个片段

例如 `a!android/os/Handler.java:98-109` 表示下表 `a` 的源码根目录、相对路径、从 1 开始且包含两端的行号。若是 `ok!` 等标识，路径是对应 ZIP/JAR 内部路径。每块 `// 导读：` 是本仓库增加的中文注释；其下是连续原文，只统一公共缩进和末尾空白。原作者英文注释保留。没有“源码 · 版本”标签的代码为教学示例、示意或调用链，不是官方逐行原文。调用链省略了无关中间层，`→` 表示推进，`⇢` 特别提醒调度、跨进程或等待边界，不等于完整 stack trace。

```bash
python3 tools/study.py check          # 不需要 SDK；检查相对链接、课号、配套题与答案、摘录结构
python3 tools/study.py show 08 -C 6   # 查看第 08 课原文件上下各 6 行，> 是讲义选中的行
python3 tools/study.py verify         # 先查结构，再逐段对照原文件和归档 SHA-256
```

SDK 按 `ANDROID_HOME`、`ANDROID_SDK_ROOT`、系统默认目录的顺序查找 `sources/android-35`，要求 `source.properties` 的 `Pkg.Revision=1`。SDK Manager 组件名称为 `sources;android-35`，同 API 的另一修订版可能移动行号。库优先查根目录 `.sources/`，再查 `GRADLE_USER_HOME`（默认 `~/.gradle`）的 `caches/modules-2/files-2.1`。缺包时可取下表中对应官方仓库的 `-sources.jar`，保持文件名放入 `.sources/`。本机单独补入的是 WorkManager，**目录被 Git 忽略**。脚本不联网，不会改动 SDK 或 Gradle 缓存。

[校验清单](tools/sources.json) 保存 Maven 坐标与归档 SHA-256；Android SDK 用修订号与实际片段比对。若校验失败先核对 artifact、出错行上下文和 source set；不要直接把行号改到能通过。`commonMain`、`jvmMain`、`androidMain` 可能分别存放公共逻辑和平台实现，遇到 `expect` 要继续找 `actual`。

## 从哪一份源码读

| 标识 | 读取版本 | 课号 | 原始来源 |
|---|---|---|---|
| `a` | `Android SDK Sources · API 35 rev 1` | 01、02、03、08、09、10、11、12、13、14 | 本地 SDK Manager → Sources for Android 35 |
| `kt` | `org.jetbrains.kotlin:kotlin-stdlib:2.1.10` | 04、05 | [sources.jar](https://repo.maven.apache.org/maven2/org/jetbrains/kotlin/kotlin-stdlib/2.1.10/kotlin-stdlib-2.1.10-sources.jar) |
| `co` | `org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm:1.10.2` | 06、07、32 | [sources.jar](https://repo.maven.apache.org/maven2/org/jetbrains/kotlinx/kotlinx-coroutines-core-jvm/1.10.2/kotlinx-coroutines-core-jvm-1.10.2-sources.jar) |
| `ok` | `com.squareup.okhttp3:okhttp:4.10.0` | 15、16、17、18、32 | [sources.jar](https://repo.maven.apache.org/maven2/com/squareup/okhttp3/okhttp/4.10.0/okhttp-4.10.0-sources.jar) |
| `lc` | `androidx.lifecycle:lifecycle-runtime-android:2.8.7` | 19 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-runtime-android/2.8.7/lifecycle-runtime-android-2.8.7-sources.jar) |
| `ac` | `androidx.activity:activity:1.9.3` | 20、22 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/activity/activity/1.9.3/activity-1.9.3-sources.jar) |
| `vm` | `androidx.lifecycle:lifecycle-viewmodel-android:2.8.7` | 20 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-viewmodel-android/2.8.7/lifecycle-viewmodel-android-2.8.7-sources.jar) |
| `sv` | `androidx.lifecycle:lifecycle-viewmodel-savedstate:2.8.7` | 20 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-viewmodel-savedstate/2.8.7/lifecycle-viewmodel-savedstate-2.8.7-sources.jar) |
| `ld` | `androidx.lifecycle:lifecycle-livedata-core:2.8.7` | 21 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/lifecycle/lifecycle-livedata-core/2.8.7/lifecycle-livedata-core-2.8.7-sources.jar) |
| `fr` | `androidx.fragment:fragment:1.5.4` | 22 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/fragment/fragment/1.5.4/fragment-1.5.4-sources.jar) |
| `nav` | `androidx.navigation:navigation-runtime:2.8.9` | 23 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/navigation/navigation-runtime/2.8.9/navigation-runtime-2.8.9-sources.jar) |
| `nc` | `androidx.navigation:navigation-common:2.8.9` | 23 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/navigation/navigation-common/2.8.9/navigation-common-2.8.9-sources.jar) |
| `rv` | `androidx.recyclerview:recyclerview:1.3.0` | 24 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/recyclerview/recyclerview/1.3.0/recyclerview-1.3.0-sources.jar) |
| `room` | `androidx.room:room-runtime-android:2.7.2` | 25、32 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/room/room-runtime-android/2.7.2/room-runtime-android-2.7.2-sources.jar) |
| `ds` | `androidx.datastore:datastore-core-android:1.1.1` | 26 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/datastore/datastore-core-android/1.1.1/datastore-core-android-1.1.1-sources.jar) |
| `pg` | `androidx.paging:paging-common-android:3.3.2` | 27 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/paging/paging-common-android/3.3.2/paging-common-android-3.3.2-sources.jar) |
| `work` | `androidx.work:work-runtime:2.9.1` | 28 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/work/work-runtime/2.9.1/work-runtime-2.9.1-sources.jar) |
| `cmp` | `androidx.compose.runtime:runtime-android:1.7.5` | 29、30 | [sources.jar](https://dl.google.com/dl/android/maven2/androidx/compose/runtime/runtime-android/1.7.5/runtime-android-1.7.5-sources.jar) |
| `hilt` | `com.google.dagger:hilt-android:2.56.2` | 31 | [sources.jar](https://repo.maven.apache.org/maven2/com/google/dagger/hilt-android/2.56.2/hilt-android-2.56.2-sources.jar) |

## 使用时的边界

- 第 08–14 课以 API 35 SDK Java 文件为准；某些 hidden API 仅用于理解原理，不是业务推荐调用方式。真机需核对系统版本和厂商改动。
- 第 15–18 课读 Square `okhttp3` 4.10.0，不是 Android 系统的 `com.android.okhttp`，也不是对 5.x 行号的保证。第 31 课的 Factory 来自 Dagger/Hilt，不把它当作 AndroidX 发布物。
- 能逐行验证的是列出的短摘录；调用链讲解、手推反例、设计取舍和断点建议是围绕该代码作的解读。`verify` 不会启动 Android、验证全部外部链接、运行 Gradle 构建或证明业务推论。

## 原始文件与署名

以下按讲义实际使用的文件记录归属。摘录不改变原始代码的许可；Android Framework、AndroidX、JetBrains Kotlin/kotlinx.coroutines、Square OkHttp 与 Dagger/Hilt 相关摘录参见 [Apache License 2.0](licenses/Apache-2.0.txt)。SDK 中 `java.*` 文件按原头部的 [GPLv2 with Classpath Exception](licenses/GPL-2.0-with-classpath-exception.txt) 标识，部分并发文件另含 Doug Lea 和 JSR-166 专家组的原始说明。具体头部可直接在上述源文件核实。中文解读与实验代码不是上游项目的一部分。

| 位置 | 课号 | 原文件署名或来源 |
|---|---|---|
| `a!java/util/HashMap.java` | 01 | Copyright (c) 1997, 2023, Oracle and/or its affiliates. All rights reserved. |
| `a!java/lang/ThreadLocal.java` | 02 | Copyright (c) 1997, 2013, Oracle and/or its affiliates. All rights reserved. |
| `a!android/os/Looper.java` | 02、08 | Copyright (C) 2006 The Android Open Source Project |
| `a!java/util/concurrent/ThreadPoolExecutor.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/AbstractExecutorService.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `a!java/util/concurrent/FutureTask.java` | 03 | OpenJDK / JSR-166，见原文件头 |
| `kt!commonMain/kotlin/util/Standard.kt` | 04 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/util/LazyJVM.kt` | 04 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/coroutines/SafeContinuationJvm.kt` | 05 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `kt!jvmMain/kotlin/coroutines/jvm/internal/ContinuationImpl.kt` | 05 | Copyright 2010-2018 JetBrains s.r.o. and Kotlin Programming Language contributors. |
| `co!commonMain/JobSupport.kt` | 06 | JetBrains / kotlinx.coroutines |
| `co!commonMain/Supervisor.kt` | 06 | JetBrains / kotlinx.coroutines |
| `co!commonMain/flow/Builders.kt` | 07 | JetBrains / kotlinx.coroutines |
| `co!commonMain/flow/StateFlow.kt` | 07 | JetBrains / kotlinx.coroutines |
| `a!android/os/Handler.java` | 08、10 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/view/ViewRootImpl.java` | 09、12 | Copyright (C) 2006 The Android Open Source Project |
| `a!android/os/MessageQueue.java` | 09 | Copyright (C) 2006 The Android Open Source Project |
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
| `ok!okhttp3/internal/connection/RealConnection.kt` | 18 | The Apache Software Foundation (ASF) / Square OkHttp |
| `ok!okhttp3/ResponseBody.kt` | 18 | Copyright (C) 2014 Square, Inc. |
| `lc!jvmMain/androidx/lifecycle/LifecycleRegistry.jvm.kt` | 19 | Copyright (C) 2017 The Android Open Source Project |
| `lc!commonMain/androidx/lifecycle/RepeatOnLifecycle.kt` | 19 | Copyright 2021 The Android Open Source Project |
| `ac!androidx/activity/ComponentActivity.kt` | 20 | Copyright 2018 The Android Open Source Project |
| `vm!commonMain/androidx/lifecycle/viewmodel/internal/ViewModelProviderImpl.kt` | 20 | Copyright 2024 The Android Open Source Project |
| `sv!androidx/lifecycle/SavedStateHandleSupport.kt` | 20 | Copyright 2021 The Android Open Source Project |
| `ld!androidx/lifecycle/LiveData.java` | 21 | Copyright (C) 2017 The Android Open Source Project |
| `fr!androidx/fragment/app/Fragment.java` | 22 | Copyright 2018 The Android Open Source Project |
| `fr!androidx/fragment/app/FragmentStateManager.java` | 22 | Copyright 2019 The Android Open Source Project |
| `ac!androidx/activity/result/ActivityResultRegistry.kt` | 22 | Copyright (C) 2020 The Android Open Source Project |
| `nav!androidx/navigation/NavController.kt` | 23 | Copyright (C) 2017 The Android Open Source Project |
| `nc!androidx/navigation/NavBackStackEntry.kt` | 23 | Copyright 2019 The Android Open Source Project |
| `rv!androidx/recyclerview/widget/RecyclerView.java` | 24 | Copyright 2018 The Android Open Source Project |
| `rv!androidx/recyclerview/widget/AsyncListDiffer.java` | 24 | Copyright 2018 The Android Open Source Project |
| `room!commonMain/androidx/room/coroutines/FlowBuilder.kt` | 25、32 | Copyright 2024 The Android Open Source Project |
| `room!commonMain/androidx/room/util/DBUtil.kt` | 25 | Copyright 2023 The Android Open Source Project |
| `room!commonMain/androidx/room/InvalidationTracker.kt` | 25 | Copyright 2024 The Android Open Source Project |
| `ds!commonMain/androidx/datastore/core/DataStoreImpl.kt` | 26 | Copyright 2023 The Android Open Source Project |
| `pg!commonMain/androidx/paging/PageFetcher.kt` | 27 | Copyright 2019 The Android Open Source Project |
| `pg!commonMain/androidx/paging/PageFetcherSnapshot.kt` | 27 | Copyright 2019 The Android Open Source Project |
| `work!androidx/work/impl/utils/EnqueueRunnable.java` | 28 | Copyright 2018 The Android Open Source Project |
| `work!androidx/work/impl/WorkerWrapper.java` | 28 | Copyright 2017 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/SnapshotState.kt` | 29、30 | Copyright 2019 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Composition.kt` | 29 | Copyright 2019 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Effects.kt` | 30 | Copyright 2020 The Android Open Source Project |
| `cmp!commonMain/androidx/compose/runtime/Composables.kt` | 30 | Copyright 2019 The Android Open Source Project |
| `hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java` | 31 | Copyright (C) 2020 The Dagger Authors. |
| `hilt!dagger/hilt/android/internal/managers/ActivityComponentManager.java` | 31 | Copyright (C) 2019 The Dagger Authors. |
| `co!commonMain/CancellableContinuation.kt` | 32 | JetBrains / kotlinx.coroutines |
