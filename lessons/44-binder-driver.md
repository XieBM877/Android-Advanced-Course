# 44 · Binder native 与驱动：请求怎样等到 reply

← [10 Binder：看似普通的方法调用在哪里换了进程](10-binder.md) · [内容目录](../CONTENTS.md) · [11 ActivityThread：从进程绑定到 Activity.onCreate](11-activity.md) →

> **本课目标**：从用户空间命令、驱动路由追到线程重入。在仓库根目录运行 `python3 tools/study.py show 44` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

同步 AIDL 调用在等 reply 时，为什么同一个线程仍可能回到业务代码？Binder 是双向命令协议，等待者不一定只是躺着睡。先限定远端、内核 Binder transport，不包括进程内直调和其他 RPC 传输。

> **源码范围**：Android 17 QPR2 · frameworks/native、Android Common Kernel 6.18。只看内核 Binder 传输路径。

## 先走调用链

```text
BpBinder → IPCThreadState.transact → 写 BC_TRANSACTION → waitForResponse → talkWithDriver → ioctl
Binder 驱动：解析命令 → binder_transaction → 目标进程读取 BR_TRANSACTION → 服务端分派
回复：BC_REPLY → 驱动 → BR_REPLY；在此之前等待循环可能处理其他命令
```

```mermaid
sequenceDiagram
    participant A as 调用线程
    participant B as 驱动
    participant C as 服务线程
    A->>B: BC_TRANSACTION
    B->>C: BR_TRANSACTION
    C->>B: 嵌套同步回调
    B->>A: BR_TRANSACTION 可重入
    A->>B: BC_REPLY 回应内层
    C->>B: 外层 BC_REPLY
    B-->>A: BR_REPLY 返回外层
```

## 对着源码推演

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:946-951`

```cpp
// 导读：同步路径即使调用方没给存结果的 Parcel，也可能用临时 reply 等完成。不要靠 reply 指针猜 oneway。
if (reply) {
    err = waitForResponse(reply);
} else {
    Parcel fakeReply;
    err = waitForResponse(&fakeReply);
}
```

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:1263-1267`

```cpp
// 导读：一次 BINDER_WRITE_READ ioctl 可承载命令写入和读取；系统调用次数不等于业务 RPC 次数。
#if defined(BINDER_WITH_KERNEL_IPC)
        if (ioctl(mProcess->mDriverFD, BINDER_WRITE_READ, &bwr) >= 0)
            err = NO_ERROR;
        else
            err = -errno;
```

**源码 · android17-6.18 @ ec1328629824**　`linux!drivers/android/binder.c:4583-4592`

```c
// 导读：BC 是用户空间给驱动的命令。这里复制交易描述结构，再交给 binder_transaction 处理，不表示所有 payload 只在这几行复制。
case BC_TRANSACTION:
case BC_REPLY: {
	struct binder_transaction_data tr;

	if (copy_from_user(&tr, ptr, sizeof(tr)))
		return -EFAULT;
	ptr += sizeof(tr);
	binder_transaction(proc, thread, &tr,
			   cmd == BC_REPLY, 0);
	break;
```

**源码 · android17-6.18 @ ec1328629824**　`linux!drivers/android/binder.c:5300-5310`

```c
// 导读：面向目标有对象信息时交付 BR_TRANSACTION；回复走 BR_REPLY。BR 是驱动给用户态的返回协议。
	struct binder_node *target_node = t->buffer->target_node;

	trd->target.ptr = target_node->ptr;
	trd->cookie =  target_node->cookie;
	binder_transaction_priority(thread, t, target_node);
	cmd = BR_TRANSACTION;
} else {
	trd->target.ptr = 0;
	trd->cookie = 0;
	cmd = BR_REPLY;
}
```

服务端被挂起的线程可以由驱动唤醒，具体线程选择与调用关系有关。Parcel 里的句柄要按进程上下文解释，不是远端 Java 引用。常说的“一次拷贝”是对典型事务数据缓冲传递的一种概括，不代表序列化、对象转换、元数据、应用解析都零成本。

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:1193-1196`

```cpp
// 导读：等待循环遇到其他命令仍可进入 executeCommand，其中包括回入的事务。等同步结果期间不要假设本地状态无人观察。
default:
    err = executeCommand(cmd);
    if (err != NO_ERROR) goto finish;
    break;
```

A 持锁把订单标成半完成，再同步问 B；B 同步回调 A，可能重入同线程看见半状态，也可能另一线程要同一锁而互等。Java 可重入锁最多解决某些同线程再次加锁，不能修复不变量。改成锁内生成不可变请求和版本、锁外 IPC、回锁校验版本提交。Kotlin `suspend` 包装也不会自动解除锁。

### BR_TRANSACTION_COMPLETE 和 BR_REPLY 是同一张回执吗？

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:1144-1146`

```cpp
// 导读：没有等待 reply 或 acquire 结果时，事务完成通知可结束该等待；同步请求需要的返回数据还没有因此出现。
case BR_TRANSACTION_COMPLETE:
    if (!reply && !acquireResult) goto finish;
    break;
```

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:1152-1158`

```cpp
// 导读：对端死亡和事务失败有不同错误码。它们不是业务接口正常返回了一个空对象。
case BR_DEAD_REPLY:
    err = DEAD_OBJECT;
    goto finish;

case BR_FAILED_REPLY:
    err = FAILED_TRANSACTION;
    goto finish;
```

**源码 · android17-qpr2-release @ 593e3052380a**　`native!libs/binder/IPCThreadState.cpp:1173-1184`

```cpp
// 导读：BR_REPLY 单独读取驱动传来的事务描述并交给 reply Parcel。服务的业务返回值还要再由上层协议解释。
case BR_REPLY:
    LOG_ALWAYS_FATAL_IF(reply == NULL, "Unexpected BR_REPLY");
    binder_transaction_data tr;
    err = mIn.read(&tr, sizeof(tr));
    ALOG_ASSERT(err == NO_ERROR, "Not enough command data for brREPLY");
    if (err != NO_ERROR) goto finish;
    if ((tr.flags & TF_STATUS_CODE) == 0) {
        reply->ipcSetDataReference(reinterpret_cast<const uint8_t*>(tr.data.ptr.buffer),
                                   tr.data_size,
                                   reinterpret_cast<const binder_size_t*>(
                                           tr.data.ptr.offsets),
                                   tr.offsets_size / sizeof(binder_size_t), freeBuffer);
```

拿一条正常同步请求画时间线：写命令 → 可能看见 TRANSACTION_COMPLETE → 继续处理命令 → 收到 REPLY 才能消费返回值。改为远端 oneway 时，`waitForResponse(nullptr, nullptr)` 仍可能出现，但它不是在等对端业务执行完。因此看到 `waitForResponse` 这个函数名，不能倒推出所有帧都是同步 AIDL。

一个服务执行写操作后、确认返回前进程消失，调用端不能只凭 DEAD_OBJECT 推断“从没发生过”。对副作用请求，把稳定操作 ID、查单与幂等留在业务协议中。这里讨论的是真正走驱动的远端路径，进程内接口直接调用不经过这些命令。

## 设计模式与取舍

Proxy/Stub 是表面接口，驱动命令与线程池承担传输和复用。同步易写但有重入、远端排队与故障传播成本。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 序列化、调度、业务提交三层拆开。 |
| OCP | 代理可替换，调用协议必须兼容。 |
| LSP | 远程实现的故障和超时要显式建模。 |
| ISP | 合并细碎查询但限制载荷。 |
| DIP | 高层依赖异步业务端口，不依赖驱动 ioctl。 |
| LoD | 不要把锁和服务端内部对象跨 IPC 暴露。 |

## 易混点与验证

- **oneway 与完成**：不等业务 reply 并不保证零等待、无缓冲压力或远端成功。
- **重入与并行**：同线程重入也能让未完成状态被观察，未必需要两条线程同时写。
- **验证**：在自有双进程测试服务记录事务 ID、tid、回调嵌套深度与锁范围；用 trace 对齐发送、对端排队和回复，避免人为制造长时间主线程阻塞。

[闭卷练习 44](../exercises/44-binder-driver.md) · ← [10 Binder：看似普通的方法调用在哪里换了进程](10-binder.md) · [内容目录](../CONTENTS.md) · [11 ActivityThread：从进程绑定到 Activity.onCreate](11-activity.md) →
