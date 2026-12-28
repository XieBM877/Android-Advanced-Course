# 31 · Hilt 与 AndroidX：Factory 在哪里接手创建

← [30 Compose：LaunchedEffect 为什么又发请求](30-compose-effects.md) · [内容目录](../CONTENTS.md) · [54 Compose 编译边界、Layout 与 Lazy 列表](54-compose-layout.md) →

> **本课目标**：区分 Dagger 组件作用域和 ViewModelStore 身份。在仓库根目录运行 `python3 tools/study.py show 31` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

项目接入 Hilt 之后，谁决定 ViewModel 是不是同一份？先有 AndroidX 的 store 查询，再有未命中时的创建。Hilt 管依赖如何组装，不替代第 20 课的身份规则。

> **源码范围**：Hilt Android 2.56.2。这里读 Dagger/Hilt 的创建入口；是否需要创建先由 AndroidX 决定。

## 先走调用链

```text
AndroidX：ViewModelProvider → store[key] → 兼容实例命中直接复用
未命中且安装了 Hilt Factory：HiltViewModelFactory.create → 查类型表 → Hilt 路径或 delegateFactory
普通 Hilt 创建：CreationExtras → SavedStateHandle → ViewModelComponent → provider.get → 返回给 AndroidX 入库
```

```mermaid
sequenceDiagram
    participant A as 页面
    participant B as Provider
    participant C as Store
    participant D as Hilt工厂
    participant E as 组件
    A->>B: 请求 ViewModel
    B->>C: 先检查缓存
    B->>D: 未命中时创建
    D->>E: 按类型选择 Provider
    E-->>B: 构造后存入 store
```

## 对着源码推演

**源码 · hilt-android:2.56.2**　`hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java:167-174`

```java
// 导读：这里按 modelClass 选择创建渠道。不是用 AndroidX 的字符串 key 做组件缓存。
public <T extends ViewModel> T create(
    @NonNull Class<T> modelClass, @NonNull CreationExtras extras) {
  if (hiltViewModelKeys.containsKey(modelClass)) {
    return hiltViewModelFactory.create(modelClass, extras);
  } else {
    return delegateFactory.create(modelClass, extras);
  }
}
```

没有走 Hilt 绑定的类型会交回原 Factory。因而看到 delegate 并不一定是错误，先核对出问题的类是否应当进入 Hilt 映射。下面只读普通注入，assisted injection 的工厂和回调是另一条分支。

**源码 · hilt-android:2.56.2**　`hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java:97-105`

```java
// 导读：从 extras 建 handle，构建该 VM 的组件，并注册清理时的生命周期通知。
RetainedLifecycleImpl lifecycle = new RetainedLifecycleImpl();
ViewModelComponent component =
    viewModelComponentBuilder
        .savedStateHandle(createSavedStateHandle(extras))
        .viewModelLifecycle(lifecycle)
        .build();
T viewModel = createViewModel(component, modelClass, extras);
viewModel.addCloseable(lifecycle::dispatchOnCleared);
return viewModel;
```

**源码 · hilt-android:2.56.2**　`hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java:112-116`

```java
// 导读：从组件暴露的多绑定表取对应 Provider，再看是否给了 assisted 创建回调。
Provider<? extends ViewModel> provider =
    EntryPoints.get(component, ViewModelFactoriesEntryPoint.class)
        .getHiltViewModelMap()
        .get(modelClass);
Function1<Object, ViewModel> creationCallback = extras.get(CREATION_CALLBACK_KEY);
```

`HiltViewModelFactory.java:122–133` 在普通路径检查映射后调用 provider.get。Kotlin 的 `@HiltViewModel class FeedVM @Inject constructor(...)` 是声明，Java 运行时入口拿的是 `Class<T>`；组件和多绑定的具体装配通常要去本项目生成目录核实，本课未假设某个生成类名。

手推两个 entry：同一 Activity 的详情 A、B 各用各自 store，就有两份 VM；每个 VM 内的 `@ViewModelScoped` 依赖按对应组件共享，不自动跨 VM。需跨 VM 共享时才评估 ActivityRetained 或更长作用域。把 Activity 或 View 闭包塞进过长寿命对象，DI 也不能自动消除泄漏。

**源码 · hilt-android:2.56.2**　`hilt!dagger/hilt/android/internal/managers/ActivityComponentManager.java:64-69`

```java
// 导读：另看 Activity 组件自身的延迟创建。这是另一层缓存，不是上面的 VM 查找。
public Object generatedComponent() {
  if (component == null) {
    synchronized (componentLock) {
      if (component == null) {
        component = createComponent();
      }
```

### 构造器参数改成运行时输入，为什么换了参数还拿到旧对象？

**源码 · hilt-android:2.56.2**　`hilt!dagger/hilt/android/internal/lifecycle/HiltViewModelFactory.java:141-159`

```java
// 导读：这才是 assisted 路径。存在 assistedFactory 但无创建回调会报错；普通和辅助绑定同时出现也不是任选其一。
} else {
  if (provider == null) {
    if (creationCallback == null) {
      throw new IllegalStateException(
          "Found @HiltViewModel-annotated class "
              + modelClass.getName()
              + " using @AssistedInject but no creation callback"
              + " was provided in CreationExtras.");
    } else {
      return (T) creationCallback.invoke(assistedFactory);
    }
  } else {
    // Creation callback could be null or non-null.
    throw new AssertionError(
        "Found the @HiltViewModel-annotated class "
            + modelClass.getName()
            + " in both the multi-bindings of "
            + "@HiltViewModelMap and @HiltViewModelAssistedMap.");
  }
```

先排除 Store 命中，再看构造。假设同一个 owner 和 key 第一次拿详情 VM，创建回调把 id=7 送入辅助工厂。下一次只是把回调里的 id 改为 8，并未改变 store 或 key，Provider 可以在进入 Hilt 之前直接返回原 VM，新的回调一次也不会执行。**创建参数不是可观察输入。**

需要同一 VM 更新内容，给它明确的选择事件；需要两份独立详情状态，选合适的页面 entry 或独立 key，并评估旧实例清理。进程恢复时，纯运行时回调和对象也不会自动进入 Bundle，必要的稳定 ID 要走可恢复的数据路径。诊断记录“有没有 create”比先翻完整生成图更快。

## 设计模式与取舍

Factory、委托和 Provider 多绑定把类型分发与对象创建分开。DI 是实现 DIP 的一种工具；若构造器仍依赖难替换的具体实现，使用注解不自动解决耦合。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 组件负责装配，VM 负责业务状态。 |
| OCP | 通过新增绑定扩展创建表，避免业务写类型分支。 |
| LSP | 备用 Factory 也要满足类型和保存状态约定。 |
| ISP | 构造器只声明实际需要的能力。 |
| DIP | 让 VM 接受 Repository 接口，以假实现做测试。 |
| LoD | 业务不要把整个组件当 Service Locator 使用。 |

## 易混点与验证

- **作用域与 owner**：对象在某组件中共享，不等于 VM 跨 owner 共享。
- **Hilt 与 AndroidX**：本课读 `com.google.dagger:hilt-android` 的 Factory，AndroidX 负责 ViewModel 契约；不是对所有 Hilt 扩展库的逐行解读。
- **验证（需要配置 Hilt 的工程）**：记录 owner、VM、注入依赖身份和 Factory 命中路径。比较旋转、两个详情 entry、退出重进，核对生成绑定与实际 scope。

[闭卷练习 31](../exercises/31-hilt.md) · ← [30 Compose：LaunchedEffect 为什么又发请求](30-compose-effects.md) · [内容目录](../CONTENTS.md) · [54 Compose 编译边界、Layout 与 Lazy 列表](54-compose-layout.md) →
