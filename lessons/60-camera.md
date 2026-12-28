# 60 · CameraX：生命周期和硬件资源租约

← [59 Macrobenchmark、Perfetto 与内存：优化怎么验收](59-benchmark.md) · [内容目录](../CONTENTS.md) · [61 Media3：播放意图、实际播放与释放](61-media.md) →

> **本课目标**：推演绑定、重绑、分析帧的释放责任。在仓库根目录运行 `python3 tools/study.py show 60` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

扫码页返回后预览黑屏，进程却还持有分析任务。先拆三种寿命：屏幕这一轮 View、绑定在 LifecycleOwner 上的 use case、分析器手上的每一帧。释放某一层不保证另两层已经结束。

> **源码范围**：Camera Lifecycle 1.4.2。

## 先走调用链

```text
ProcessCameraProvider.bindToLifecycle → LifecycleCameraRepository 关联 owner 和用例
ON_START → setActive → 协调活跃集合；ON_STOP → setInactive → 暂停或恢复其他 owner
ON_DESTROY → unregisterLifecycle；分析回调另行负责交还帧
```

```mermaid
sequenceDiagram
    participant A as 页面
    participant B as Provider
    participant C as Owner
    participant D as 仓库
    participant E as 硬件
    participant F as 分析器
    participant G as 帧
    A->>B: 绑定 Preview 与分析用例
    C->>D: ON_START
    D->>E: 恢复对应使用者
    F->>G: 读取完成后交还
    C->>D: ON_STOP
    D->>E: 必要时恢复上一个使用者
```

## 对着源码推演

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:543-546`

```java
// 导读：生命周期开始触发活跃协调，不是每次重组都要重新申请相机。
@OnLifecycleEvent(Lifecycle.Event.ON_START)
public void onStart(LifecycleOwner lifecycleOwner) {
    mLifecycleCameraRepository.setActive(lifecycleOwner);
}
```

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:397-409`

```java
// 导读：注意并发模式的条件。普通竞争下先暂停旧 owner，再调整活跃顺序，最后恢复当前使用者。
    if (mCameraCoordinator == null || (mCameraCoordinator.getCameraOperatingMode()
            != CameraCoordinator.CAMERA_OPERATING_MODE_CONCURRENT)) {
        LifecycleOwner currentActiveLifecycleOwner = mActiveLifecycleOwners.peek();
        if (!lifecycleOwner.equals(currentActiveLifecycleOwner)) {
            suspendUseCases(currentActiveLifecycleOwner);

            mActiveLifecycleOwners.remove(lifecycleOwner);
            mActiveLifecycleOwners.push(lifecycleOwner);
        }
    }
}

unsuspendUseCases(lifecycleOwner);
```

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:421-432`

```java
// 导读：当前 owner 停止后从活跃集合移除；若还有候选，恢复先前的使用者。
void setInactive(LifecycleOwner lifecycleOwner) {
    synchronized (mLock) {
        // Removes stopped lifecycleOwner from active list.
        mActiveLifecycleOwners.remove(lifecycleOwner);
        suspendUseCases(lifecycleOwner);

        // Start up LifecycleCameras controlled by the next LifecycleOwner if there are still
        // active LifecycleOwners.
        if (!mActiveLifecycleOwners.isEmpty()) {
            LifecycleOwner newActiveLifecycleOwner = mActiveLifecycleOwners.peek();
            unsuspendUseCases(newActiveLifecycleOwner);
        }
```

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:563-566`

```java
// 导读：最终销毁时注销这一生命周期，和临时停止分开。
@OnLifecycleEvent(Lifecycle.Event.ON_DESTROY)
public void onDestroy(LifecycleOwner lifecycleOwner) {
    mLifecycleCameraRepository.unregisterLifecycle(lifecycleOwner);
}
```

典型轨迹：A 预览，B 也需要相机；普通模式下 B 活跃可能使 A 暂停，B 退出后 A 得以恢复。若 B 绑到比自身 View 更长寿的 owner，设备资源与界面状态就可能错位。还要查绑定任务是否在权限返回后误操作旧页面。`ProcessCameraProvider` 第 678–683 行的 unbindAll 是全局性动作，不能随便用它清掉其他模块的用例。

教学示例（同步分析，非库源码）：`try { analyze(image) } finally { image.close() }`。若分析真正异步，必须等最后一个使用者完成后再交还，或先复制必要数据。立即关闭会让异步读取失效，永不关闭则会拖住帧管线。Java executor 与 Kotlin 协程都必须定义谁负责异常和取消路径。

### 同一 owner 加分析用例和切到另一台相机，为什么结果不同？

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:293-303`

```java
// 导读：普通非并发模式会检查这个 owner 下的其他 LifecycleCamera。已有另一台且仍绑定用例时拒绝，而不是无条件替换。
if (mCameraCoordinator == null || (mCameraCoordinator.getCameraOperatingMode()
        != CameraCoordinator.CAMERA_OPERATING_MODE_CONCURRENT)) {
    for (Key key : lifecycleCameraKeySet) {
        LifecycleCamera camera = Preconditions.checkNotNull(mCameraMap.get(key));
        if (!camera.equals(lifecycleCamera) && !camera.getUseCases().isEmpty()) {
            throw new IllegalArgumentException(
                    "Multiple LifecycleCameras with use cases "
                            + "are registered to the same LifecycleOwner.");
        }
    }
}
```

**源码 · camera-lifecycle:1.4.2**　`cam!androidx/camera/lifecycle/LifecycleCameraRepository.java:305-318`

```java
// 导读：设置用例配置并完成 bind 之后再看生命周期。若绑定到来时已经 STARTED，就直接尝试激活，不必再等下一次 ON_START。
try {
    lifecycleCamera.getCameraUseCaseAdapter().setViewPort(viewPort);
    lifecycleCamera.getCameraUseCaseAdapter().setEffects(effects);
    lifecycleCamera.bind(useCases);
} catch (CameraUseCaseAdapter.CameraException e) {
    throw new IllegalArgumentException(e);
}

// The target LifecycleCamera has use case bound. If the target LifecycleOwner has been
// started, set the target LifecycleOwner as active.
if (lifecycleOwner.getLifecycle().getCurrentState().isAtLeast(
        Lifecycle.State.STARTED)) {
    setActive(lifecycleOwner);
}
```

| 现场 | 应优先核对 |
|---|---|
| 同一台相机组合 Preview 与 ImageAnalysis | 不命中“另一台相机”的判断，仍要看设备能否支持组合和分辨率 |
| 同一 owner 仍挂后摄用例，又尝试绑定不同的前摄 LifecycleCamera | 普通模式可能在仓库检查时就拒绝，连分析回调都还没机会开始 |
| 两个不同 owner 先后活跃 | 回到上面的活跃使用者协调，不能把本段异常当成唯一答案 |

复现黑屏时把绑定入口的异常、当前 owner、实际相机、用例集合与第一个有效帧分开记录。切换摄像头先限定自己拥有的用例再重绑；如果权限回调已晚于页面离开，先判断宿主，避免对不存在的视图重新建立会话。

## 设计模式与取舍

生命周期观察协调有限资源的租用，绑定与活跃状态分离使页面切换不必每次重建全部对象。代价是资源转移需要清晰的终点。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 显示、采集、分析和释放分开。 |
| OCP | 将分析器作为可替换用例。 |
| LSP | 每个分析器必须遵守帧所有权。 |
| ISP | 页面只管理自己的绑定。 |
| DIP | 业务处理器依赖抽取出的帧数据。 |
| LoD | 不要借全局 unbindAll 处理局部清理。 |

## 易混点与验证

- **暂停与解绑**：暂时不活跃不一定需要销毁整套用例。
- **关闭帧与停止任务**：异步使用时必须明确最后使用者。
- **验证（真机）**：分别量绑定次数、活跃 owner 和未释放帧数。模拟拒绝权限、快速进出、分析异常和切换两个扫码入口。

[闭卷练习 60](../exercises/60-camera.md) · ← [59 Macrobenchmark、Perfetto 与内存：优化怎么验收](59-benchmark.md) · [内容目录](../CONTENTS.md) · [61 Media3：播放意图、实际播放与释放](61-media.md) →
