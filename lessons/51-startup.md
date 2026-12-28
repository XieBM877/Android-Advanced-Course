# 51 · App Startup、AppCompat 与 Core KTX：启动隐形成本

← [24 RecyclerView：复用的到底是什么](24-recycler.md) · [内容目录](../CONTENTS.md) · [52 SavedStateRegistry、Activity Result 与 Lifecycle 测试](52-savedstate.md) →

> **本课目标**：找出初始化依赖图和首屏视图创建顺序。在仓库根目录运行 `python3 tools/study.py show 51` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

明明删掉了 Application 里的初始化，冷启动仍做了同一件事。不要只搜调用点：先看 manifest 合并产物、Provider 和初始化依赖，再分开追 Activity 的 View 创建与布局回调。

> **源码范围**：Startup 1.1.1、AppCompat 1.7.0、Core KTX 1.15.0。依赖初始化、视图创建与布局回调是三个入口。

## 先走调用链

```text
进程绑定 → InitializationProvider → AppInitializer → 依赖递归 → Initializer.create
Activity 阶段：AppCompatDelegateImpl.installViewFactory → LayoutInflater.Factory2 → 视图创建
View.doOnLayout → 已布局且没请求重排时直接执行，否则等待下一次布局
```

```mermaid
sequenceDiagram
    participant A as 系统
    participant B as 启动Provider
    participant C as AppInitializer
    participant D as 依赖项
    participant E as 业务项
    participant F as Activity
    participant G as Inflater
    participant H as UI
    participant I as View
    A->>B: 安装组件
    B->>C: 解析初始化入口
    C->>D: 先初始化缺失依赖
    C->>E: 再调用 create
    F->>G: 安装兼容工厂
    H->>I: 按布局状态决定立即或延迟
```

## 对着源码推演

**源码 · startup-runtime:1.1.1**　`st!androidx/startup/AppInitializer.java:155-163`

```java
// 导读：正在访问的集合用于识别环，已完成的 map 用来复用；不能只用一个 visited 布尔值混淆二者。
if (initializing.contains(component)) {
    String message = String.format(
            "Cannot initialize %s. Cycle detected.", component.getName()
    );
    throw new IllegalStateException(message);
}
Object result;
if (!mInitialized.containsKey(component)) {
    initializing.add(component);
```

**源码 · startup-runtime:1.1.1**　`st!androidx/startup/AppInitializer.java:167-180`

```java
// 导读：依赖完成才创建目标。依赖顺序明确，不表示无关任务自动并行或移入后台。
List<Class<? extends Initializer<?>>> dependencies =
        initializer.dependencies();

if (!dependencies.isEmpty()) {
    for (Class<? extends Initializer<?>> clazz : dependencies) {
        if (!mInitialized.containsKey(clazz)) {
            doInitialize(clazz, initializing);
        }
    }
}
if (StartupLogger.DEBUG) {
    StartupLogger.i(String.format("Initializing %s", component.getName()));
}
result = initializer.create(mContext);
```

A 依赖 B、C，二者都依赖 D。在这个顺序且全部首次成功时可得到 D、B、C、A，D 不应做两次；D 若反过来依赖 A，会撞上正在访问的集合。只删 D 的自动入口不一定延迟它，A 仍可沿依赖拉起。用第 11 课安装 Provider 的位置判断是否早于 Application.onCreate。

**源码 · appcompat:1.7.0**　`ap!androidx/appcompat/app/AppCompatDelegateImpl.java:1687-1696`

```java
// 导读：已存在的 Factory 可能阻止 AppCompat 安装。自定义换肤或埋点工厂必须考虑委托链。
public void installViewFactory() {
    LayoutInflater layoutInflater = LayoutInflater.from(mContext);
    if (layoutInflater.getFactory() == null) {
        LayoutInflaterCompat.setFactory2(layoutInflater, this);
    } else {
        if (!(layoutInflater.getFactory2() instanceof AppCompatDelegateImpl)) {
            Log.i(TAG, "The Activity's LayoutInflater already has a Factory installed"
                    + " so we can not install AppCompat's");
        }
    }
```

**源码 · core-ktx:1.15.0**　`cx!androidx/core/view/View.kt:66-72`

```kotlin
// 导读：Kotlin KTX 不是固定 post；状态满足时进入当前栈。Java 写监听器也要区分首次布局和已经布局。
public inline fun View.doOnLayout(crossinline action: (view: View) -> Unit) {
    if (isLaidOut && !isLayoutRequested) {
        action(this)
    } else {
        doOnNextLayout { action(it) }
    }
}
```

三个片段属于不同库的独立入口，用来按时间分摊首屏成本。先判断首帧是否真依赖某初始化，再把可延迟项按使用场景触发，记录从启动移到第一次点击的成本。

### 为什么声明“延迟初始化”后仍在首屏做了工作？

**源码 · startup-runtime:1.1.1**　`st!androidx/startup/AppInitializer.java:126-129`

```java
// 导读：isEagerlyInitialized 查的是 mDiscovered，而不是是否已经有一份结果。这两个问题可以给出不同答案。
public boolean isEagerlyInitialized(@NonNull Class<? extends Initializer<?>> component) {
    // If discoverAndInitialize() was never called, then nothing was eagerly initialized.
    return mDiscovered.contains(component);
}
```

**源码 · startup-runtime:1.1.1**　`st!androidx/startup/AppInitializer.java:184-190`

```java
// 导读：创建成功才从递归路径移除并写入 mInitialized；已经完成的依赖可以直接返回缓存结果。
        initializing.remove(component);
        mInitialized.put(component, result);
    } catch (Throwable throwable) {
        throw new StartupException(throwable);
    }
} else {
    result = mInitialized.get(component);
```

先不要把几个集合都翻译成“已初始化”。设 A 是 manifest 发现的唯一入口，A 依赖 B，B 不在发现集合里。当递归正在进入 B 时，路径集合含 A、B，结果表还没 B；B 返回后，结果表有 B，路径集合只剩 A；A 结束后，两者都在结果表。**B 完全可能没被直接发现却已经执行。**

对照实验分三组：保持 A→B 不变只删 B 的直接入口；再切断 A 对 B 的启动期依赖；最后在第一次真实使用前显式请求 B。分别量启动和首次使用。若启动段没减，先查是否还有其他可达路径，不要转头就怀疑 AppCompat 的布局耗时。图库创建、依赖图和 doOnLayout 是不同阶段，不要把三套库当作一条必经栈。

## 设计模式与取舍

初始化依赖是带环检测的图遍历，Factory2 是视图创建扩展，KTX 是时机判断的便利封装。三者都隐藏了调用时机。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 把全局初始化与首屏准备分开。 |
| OCP | 通过声明依赖替代集中手排顺序。 |
| LSP | 包装工厂保留原有主题与控件语义。 |
| ISP | 初始化器只拿应用范围上下文。 |
| DIP | 业务不要假设所有组件已预热。 |
| LoD | 不通过反射替换已有工厂内部字段。 |

## 易混点与验证

- **惰性与挪成本**：首帧变快但首次点击变慢仍需评审。
- **已 layout 与本轮稳定**：已请求重排时不能照旧尺寸执行。
- **验证**：看 merged manifest，按初始化器打印 trace，比较冷启动和首次点击；在同一控件 layout 前后分别调用 doOnLayout。

[闭卷练习 51](../exercises/51-startup.md) · ← [24 RecyclerView：复用的到底是什么](24-recycler.md) · [内容目录](../CONTENTS.md) · [52 SavedStateRegistry、Activity Result 与 Lifecycle 测试](52-savedstate.md) →
