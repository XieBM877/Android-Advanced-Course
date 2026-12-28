# 10 · Binder：看似普通的方法调用在哪里换了进程

← [41 DeliQueue 的睡眠握手：如何避免丢唤醒](41-wake-race.md) · [内容目录](../CONTENTS.md) · [44 Binder native 与驱动：请求怎样等到 reply](44-binder-driver.md) →

> **本课目标**：辨认本地分支、Proxy、Stub 和线程切换边界。在仓库根目录运行 `python3 tools/study.py show 10` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

`messenger.send(msg)` 看上去像普通 Java 方法。它可能只在本进程转一次手，也可能穿过 Binder。关键是判断**手里的接口实际指向本地对象还是远端代理**，然后再判断业务在哪个线程执行。

> **源码范围**：Android SDK 35 rev 1。区分进程内直调、跨进程传输和随后入队；生成 AIDL 仅作调用关系说明。

## 先走调用链

```text
发送方：Messenger.send → IMessenger.send；本地可直接到 MessengerImpl.send
远端：生成的 Proxy → BinderProxy.transact → transactNative ⇢ Binder driver ⇢ 目标进程 Binder 线程
接收方：Binder.execTransact → onTransact → Stub 分派 → MessengerImpl.send → Handler.sendMessage ⇢ 目标 Looper
```

```mermaid
sequenceDiagram
    participant A as 调用方
    participant B as 代理
    participant C as Binder驱动
    participant D as 目标进程
    participant E as Handler
    participant F as Looper
    A->>B: 远端 Messenger.send
    B->>C: 提交事务
    C->>D: Stub 分派
    D->>E: 记录身份后 sendMessage
    E->>F: 进入目标队列等待执行
```

## 对着源码推演

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Binder.java:878-883`

```java
// 导读：描述符匹配时本地 Binder 可返回已附着的接口对象。不是每次都要序列化。
public @Nullable IInterface queryLocalInterface(@NonNull String descriptor) {
    if (mDescriptor != null && mDescriptor.equals(descriptor)) {
        return mOwner;
    }
    return null;
}
```

典型生成的 `Stub.asInterface` 尝试取本地接口，类型也匹配时可以直接返回；拿不到才构造代理。这是 AIDL 胶水的阅读模型，本套 SDK 源码不是内核源码。`Messenger` 的 IBinder 构造在 `Messenger.java:148` 调用 asInterface，send 则把 Message 交给 `mTarget`。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/BinderProxy.java:585-590`

```java
// 导读：远端代理进入 native 边界，code 选择事务，data 是请求载荷，reply 是否有用取决于协议。
try {
    final boolean result = transactNative(code, data, reply, flags);

    if (reply != null && !warnOnBlocking) {
        reply.addFlags(Parcel.FLAG_IS_REPLY_FROM_BLOCKING_ALLOWED_OBJECT);
    }
```

跨进程时传输由 Parcel 表达的内容，不是让两边共享同一个 Java 引用。同步 AIDL 调用通常要等待对端处理；远端 `oneway` 不等待业务结果，但也不表示目标 UI 已完成。**本地直调不会因为声明 oneway 就自动换到 Binder 线程。** 对端退出等问题还要按 RemoteException 处理。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Handler.java:937-941`

```java
// 导读：先在接收事务的上下文记录 callingUid，再投递消息。真正的消费线程由 Handler 决定。
private final class MessengerImpl extends IMessenger.Stub {
    public void send(Message msg) {
        msg.sendingUid = Binder.getCallingUid();
        Handler.this.sendMessage(msg);
    }
```

这里有两次不同的交接：IPC 把执行带到目标进程，Handler 把动作送到指定线程。若在稍后 UI 回调才调用 `Binder.getCallingUid()`，已经不一定处于原事务上下文。不要信任发送者自填的身份字段。Java 把 RemoteException 作为受检异常，Kotlin 没有强制 catch，并不代表故障消失。

### 同一句 send，为什么本地与远端的返回边界不同？

把“接口对象从哪来”和“接口最后做了什么”连起来。下面是 Android 框架对胶水代码的两个可见调用点；生成的 `IMessenger.Stub` 本体不在这两段里，不能把概念链当成实际栈帧。

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Messenger.java:147-149`

```java
// 导读：构造时把 IBinder 交给 Stub.asInterface。此时决定的是接口实现，不是负责执行 UI 的 Looper。
public Messenger(IBinder target) {
    mTarget = IMessenger.Stub.asInterface(target);
}
```

**源码 · Android SDK Sources · API 35 rev 1**　`a!android/os/Messenger.java:58-60`

```java
// 导读：send 本身没有切线程或等待 Handler 回调完成的代码。真正的传输在 mTarget 的具体实现中。
public void send(Message message) throws RemoteException {
    mTarget.send(message);
}
```

| 断点 | 同进程直接接口 | 跨进程代理 |
|---|---|---|
| `Messenger.send` | 调用线程 | 调用线程 |
| `MessengerImpl.send` | 可以仍在原线程 | 目标进程的 Binder 调用上下文 |
| `handleMessage` | 目标 Handler 的 Looper | 仍是目标 Handler 的 Looper |

想判断是否送达，不能用调用端 `send` 返回代替接收端处理完成。比如对端已经开始退出队列，`MessengerImpl.send` 里的 `Handler.sendMessage` 有布尔返回值，包装方法却是 void，并没有把这个结果回传。若需求是确认“草稿已保存”，应让接收端在真正提交后按请求 ID 回一个明确结果，并处理超时和重放。

## 设计模式与取舍

AIDL Proxy 隐藏传输细节，Stub 接收并分派；Messenger 再把接口适配到队列。位置透明很方便，但方法签名不能表达所有延迟、失败和重入代价。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 分开编解码、身份校验和 UI 更新。 |
| OCP | 增加服务端实现可保持接口稳定，协议演进需兼容。 |
| LSP | 远端有独立失败与延迟，不能假装完全等同本地函数。 |
| ISP | IPC 契约只传必要字段，避免频繁碎调用。 |
| DIP | 业务依赖端口接口，Binder 代理留在接入层。 |
| LoD | 不要把生成的 Parcel 格式渗入 UI。 |

## 易混点与验证

- **Binder 线程与主线程**：普通远程 Stub 回调可并发；Messenger 在此实现转投到同一 Handler 后才串行。
- **同步返回与业务完成**：就算投递方法已经返回，队列里的 render 也可能还没执行。
- **验证（设备）**：在自有调试应用对比同进程和 `:worker` 服务，记录两端 PID、TID、Stub 入口及 Handler 回调。不要依靠线程名字判断是否跨进程。

[闭卷练习 10](../exercises/10-binder.md) · ← [41 DeliQueue 的睡眠握手：如何避免丢唤醒](41-wake-race.md) · [内容目录](../CONTENTS.md) · [44 Binder native 与驱动：请求怎样等到 reply](44-binder-driver.md) →
