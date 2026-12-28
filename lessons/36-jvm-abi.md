# 36 · Java 反射与 Kotlin 字节码：泛型去哪了

← [05 suspend：回调先到和后到为何都能继续](05-continuation.md) · [内容目录](../CONTENTS.md) · [06 Job：一个子任务失败，谁要陪它结束](06-job.md) →

> **本课目标**：读 descriptor、Signature、Continuation 与状态机的真实输出。在仓库根目录运行 `python3 tools/study.py show 36` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`Call<List<User>>` 的 List 在 JVM 已经擦除，Retrofit 为什么还能选对 Converter？请分开画三层：JVM 调用约定、可选的泛型元数据、编译器为恢复执行生成的状态机。

> **源码范围**：Retrofit 3.0.0、Kotlin/JVM stdlib 2.1.10。分别读 JVM 产物和库的反射消费端。

## 先走调用链

```text
Kotlin suspend 接口 → JVM 方法参数末尾 Continuation，返回 Object
反射 Method → getGenericParameterTypes → ParameterizedType → 实际结果类型
有后续语句的调用者 → 保存局部与 label → 可能挂起 → invokeSuspend 恢复
```

```mermaid
sequenceDiagram
    participant A as 调用端
    participant B as 生成方法
    participant C as 挂起函数
    participant D as 回调
    participant E as 状态机
    A->>B: 带 Continuation 调用
    B->>C: 保存后续要用的变量
    C-->>A: 返回挂起标记
    D->>E: resumeWith
    E->>B: 从对应 label 继续
    B-->>A: 交付结果
```

## 对着源码推演

教学对照：`suspend fun load(id: Long): List<Row>` 从 Java 调用约定看类似 `Object load(long, Continuation<? super List<Row>>)`。descriptor 只有参数和返回的运行时类型；泛型 Signature 另存嵌套的 List、Row 和通配符。`Class<?>` 能指出是 List，`ParameterizedType` 才能继续向内走。Java 接口上的方法注解、形参注解又是另一份元数据，不要只保留类名。

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:46-54`

```java
// 导读：末尾 Continuation 的泛型参数通常是下界，若外包装为 Response 还要再取内部业务类型。
if (isKotlinSuspendFunction) {
  Type[] parameterTypes = method.getGenericParameterTypes();
  Type responseType =
      Utils.getParameterLowerBound(
          0, (ParameterizedType) parameterTypes[parameterTypes.length - 1]);
  if (getRawType(responseType) == Response.class && responseType instanceof ParameterizedType) {
    // Unwrap the actual body type from Response<T>.
    responseType = Utils.getParameterUpperBound(0, (ParameterizedType) responseType);
    continuationWantsResponse = true;
```

**源码 · retrofit:3.0.0**　`rt!retrofit2/HttpServiceMethod.java:71-79`

```java
// 导读：对普通方法看泛型返回类型；挂起方法构造供适配器选择的 Call 类型。两路最后仍要问适配器要响应类型。
  adapterType = new Utils.ParameterizedTypeImpl(null, Call.class, responseType);
  annotations = SkipCallbackExecutorImpl.ensurePresent(annotations);
} else {
  adapterType = method.getGenericReturnType();
}

CallAdapter<ResponseT, ReturnT> callAdapter =
    createCallAdapter(retrofit, method, adapterType, annotations);
Type responseType = callAdapter.responseType();
```

**源码 · kotlin-stdlib:2.1.10**　`kt!jvmMain/kotlin/coroutines/jvm/internal/ContinuationImpl.kt:31-39`

```kotlin
// 导读：特殊标记意味着还没完成；不能拿它强转成 Row，也不能把每个挂起点理解为起线程。
val outcome: Result<Any?> =
    try {
        val outcome = invokeSuspend(param)
        if (outcome === COROUTINE_SUSPENDED) return
        Result.success(outcome)
    } catch (exception: Throwable) {
        Result.failure(exception)
    }
releaseIntercepted() // this state machine instance is terminating
```

**读字节码的顺序**：运行 `python3 labs/run.py abi`，查 `descriptor`、`Signature`、`getCOROUTINE_SUSPENDED`、`label`、`tableswitch` 和 `throwOnFailure`。看真正需要跨越挂起点的局部变量；纯尾调用可能直接传递 continuation，没有独立状态机。别死背 L$0 等编译器私有字段名。Kotlin 默认参数的辅助入口、扩展函数接收者也可能改变 Java 看到的参数形状，不能从 Kotlin 源码列数直接推反射下标。

**发布事故**：debug 能解析，压缩后找不到返回类型。先比较 release 产物的接口、Signature、运行时注解及合并的 consumer rules，复现一个最小接口，再定向修规则；不要直接关闭全项目压缩。`inline reified` 可以在内联调用点利用类型信息，不会凭空恢复一个已经没有 Signature 的第三方方法。

### 本仓库的实际输出怎样读

用 [AbiLab.kt](../labs/AbiLab.kt) 和 `kotlin-compiler-embeddable:2.1.10` 编译到 JVM 17。下面只列本机 `javap -v` 输出中的三个定位点，省略了常量池及中间指令，并非上游源码。

```text
public abstract java.lang.Object users(long, kotlin.coroutines.Continuation<? super java.util.List<java.lang.String>>);
public static final java.lang.Object keepAcrossPause(int, kotlin.coroutines.Continuation<? super java.lang.Integer>);
65: tableswitch   { // 0 to 1
```

第一行真正返回的业务类型写在最后一个参数的下界，`getReturnType()` 得到的 Object 并不是目标 DTO。第二个方法把 `seed * 2` 保存到挂起点之后再加一，本次生成的 `label` 被用来选择 0、1 两个分支。再去同一输出找 `direct()`：它直接把 `delay` 的完成交还给上层，并没有同样的恢复后运算。**要先看正在反汇编的方法，再看指令**，不能在整个文件里搜到一个 switch 就认定每个 suspend 方法都会生成它。

### 为什么读取通配符下界，不能一律取上界？

**源码 · retrofit:3.0.0**　`rt!retrofit2/Utils.java:347-353`

```java
// 导读：这是 Retrofit 的定向解析工具，而不是能安全处理所有 Type 的万能反射函数。调用方已假定指定位置是符合预期的参数化签名。
static Type getParameterLowerBound(int index, ParameterizedType type) {
  Type paramType = type.getActualTypeArguments()[index];
  if (paramType instanceof WildcardType) {
    return ((WildcardType) paramType).getLowerBounds()[0];
  }
  return paramType;
}
```

把本课实验的 `Continuation<? super List<String>>` 展开：第一层原始类型是 Continuation，实际参数 0 是通配符；该通配符下界是 `List<String>`，上界是 Object。继续取 List 的参数 0 才得到 String。若只读方法的 erased return type，或第一步就取通配符上界，结果都会太宽，转换器无法据此知道列表元素类型。

对照普通 Java 返回 `Call<List<String>>`：外层由返回类型表达，不必去最后一个参数中找 Continuation。不要把两种入口拼成一条固定反射公式，也不要把这里的方法用于 `? extends Row` 的下界提取，那种通配符可能根本没有下界。查看 bytecode 时应同时标出是哪一个方法的 descriptor、Signature 和指令，而不是仅在整个 class 中搜到关键词。

## 设计模式与取舍

反射把声明转换成运行期类型模型，编译器状态机把跨时间控制流显式化。前者解决选谁解析，后者解决在哪里继续。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 类型解析不负责调度。 |
| OCP | 通过适配器扩展返回外形。 |
| LSP | 普通返回与挂起完成的错误出口要等价。 |
| ISP | 业务不应接收原始 Continuation 参数。 |
| DIP | 依赖可测试的 API 声明，不绑定生成类名。 |
| LoD | 别把字节码字段当稳定 ABI。 |

## 易混点与验证

- **擦除与完全无信息**：descriptor 擦除参数化类型，不代表声明处泛型元数据必然不存在。
- **Object 与 Any 业务类型**：这里的 Object 是结果或标记的载体，不代表作者想返回任意对象。
- **验证**：对照有后续运算和直接返回的两个方法，若并非都有 tableswitch，不是反编译器漏了逻辑。

[闭卷练习 36](../exercises/36-jvm-abi.md) · ← [05 suspend：回调先到和后到为何都能继续](05-continuation.md) · [内容目录](../CONTENTS.md) · [06 Job：一个子任务失败，谁要陪它结束](06-job.md) →
