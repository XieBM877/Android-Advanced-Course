# 61 · Media3：播放意图、实际播放与释放

← [60 CameraX：生命周期和硬件资源租约](60-camera.md) · [内容目录](../CONTENTS.md) · [62 Glance 与 Wear：低功耗界面的更新预算](62-glance-wear.md) →

> **本课目标**：区别应用线程的状态和播放线程的真实工作。在仓库根目录运行 `python3 tools/study.py show 61` 可阅读下列片段的上下文。[版本与摘录规则](../SOURCES.md)

按钮已经显示“暂停”，耳机里却没声音。播放意愿、准备程度与当前是否真正处于播放状态不是一个布尔量。再加一层：应用看到的状态和播放线程完成资源释放也可能不在同一时刻。

> **源码范围**：Media3 ExoPlayer 1.1.0。

## 先走调用链

```text
应用线程 → 校验 applicationLooper → 发播放命令 → 播放线程 Handler 执行
PlaybackInfo → isPlaying 派生判断 → listener 通知 UI
release → 内部 MSG_RELEASE → releaseInternal → 等待完成或超时
```

```mermaid
sequenceDiagram
    participant A as 页面
    participant B as 播放器
    participant C as 播放线程
    participant D as 状态
    A->>B: 请求播放
    B->>C: 投递命令
    C->>D: 更新准备和抑制条件
    D-->>A: 报告是否播放
    A->>B: 由 owner 发起 release
    B->>C: MSG_RELEASE 并等待完成
```

## 对着源码推演

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/PlaybackInfo.java:579-583`

```java
// 导读：READY、playWhenReady、没有抑制原因三个条件缺一不可。这个判断仍不是物理扬声器音量检测。
public boolean isPlaying() {
  return playbackState == Player.STATE_READY
      && playWhenReady
      && playbackSuppressionReason == Player.PLAYBACK_SUPPRESSION_REASON_NONE;
}
```

例如列表页切到下个视频，playWhenReady 仍 true，但新媒体处于 BUFFERING，应该展示等待而不是误报用户暂停。若 READY 且允许播放却无声，再看静音、音轨选择和音频路由，不能从 isPlaying 推出扬声器必出声。

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/ExoPlayerImpl.java:2783-2788`

```java
// 导读：检查的是该实例配置的应用 Looper 线程，不等于所有工作都在主线程完成。
private void verifyApplicationThread() {
  // The constructor may be executed on a background thread. Wait with accessing the player from
  // the app thread until the constructor finished executing.
  constructorFinished.blockUninterruptible();
  if (Thread.currentThread() != getApplicationLooper().getThread()) {
    String message =
```

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/ExoPlayerImplInternal.java:446-453`

```java
// 导读：release 向播放线程发消息，并在此实现中等待有界时间。已经释放或播放线程不再存活有提前返回。
public synchronized boolean release() {
  if (released || !playbackLooper.getThread().isAlive()) {
    return true;
  }
  handler.sendEmptyMessage(MSG_RELEASE);
  waitUninterruptibly(/* condition= */ () -> released, releaseTimeoutMs);
  return released;
}
```

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/ExoPlayerImpl.java:1026-1033`

```java
// 导读：内部返回失败时会发出明确的释放超时错误。不要把这条路径当作无条件立即返回。
if (!internalPlayer.release()) {
  // One of the renderers timed out releasing its resources.
  listeners.sendEvent(
      Player.EVENT_PLAYER_ERROR,
      listener ->
          listener.onPlayerError(
              ExoPlaybackException.createForUnexpected(
                  new ExoTimeoutException(ExoTimeoutException.TIMEOUT_OPERATION_RELEASE),
```

页面播放器和由媒体服务持有的长寿命会话要分开设计。前者离开可按产品策略停止并释放，后者不应因一次旋转就误杀整个播放会话。页面需解绑视图与监听器；服务负责最终 release。Java listener 或 Kotlin Flow 要把观察操作调度到指定线程。

### 为什么收到了准备状态变化，却没收到 onIsPlayingChanged？

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/ExoPlayerImpl.java:2084-2095`

```java
// 导读：准备状态和播放意愿有各自的变化判断，一项变化不要求另一项也变化。
if (playbackStateChanged) {
  listeners.queueEvent(
      Player.EVENT_PLAYBACK_STATE_CHANGED,
      listener -> listener.onPlaybackStateChanged(newPlaybackInfo.playbackState));
}
if (playWhenReadyChanged) {
  listeners.queueEvent(
      Player.EVENT_PLAY_WHEN_READY_CHANGED,
      listener ->
          listener.onPlayWhenReadyChanged(
              newPlaybackInfo.playWhenReady, playWhenReadyChangeReason));
}
```

**源码 · media3-exoplayer:1.1.0**　`media!androidx/media3/exoplayer/ExoPlayerImpl.java:2096-2108`

```java
// 导读：抑制原因及最终 isPlaying 分别比较前后快照。这里做的是按变化排入通知，不是每次状态刷新都广播全部属性。
if (previousPlaybackInfo.playbackSuppressionReason
    != newPlaybackInfo.playbackSuppressionReason) {
  listeners.queueEvent(
      Player.EVENT_PLAYBACK_SUPPRESSION_REASON_CHANGED,
      listener ->
          listener.onPlaybackSuppressionReasonChanged(
              newPlaybackInfo.playbackSuppressionReason));
}
if (previousPlaybackInfo.isPlaying() != newPlaybackInfo.isPlaying()) {
  listeners.queueEvent(
      Player.EVENT_IS_PLAYING_CHANGED,
      listener -> listener.onIsPlayingChanged(newPlaybackInfo.isPlaying()));
}
```

把一次切源过程拆成相邻快照。假设下表每一步都形成独立的状态更新，只看 isPlaying 这一项：

| 步骤 | 播放状态 | 意愿 | 受抑制 | isPlaying / 是否改变 |
|---|---|---|---|---|
| 初始 | BUFFERING | false | 否 | false，作为基准 |
| 点击播放 | BUFFERING | true | 否 | false，未变 |
| 缓冲完成 | READY | true | 否 | true，改变 |
| 出现抑制 | READY | true | 是 | false，改变 |
| 此时再暂停 | READY | false | 是 | false，未变 |

所以只监听 isPlaying 并不能重建“用户有没有点暂停”。加载提示看准备和加载状态，控制按钮区分意图与限制，实际播放统计还需说明采样口径。若业务要精确区分手动与策略暂停，还需保留原因，而非把 false 一律算作用户操作。

## 设计模式与取舍

播放器门面把多线程命令包装成状态接口。优点是 UI 不直接驱动解码，代价是必须区分意图、状态与完成信号。

下面是用[六项设计原则](../DESIGN.md)做的评审，包含业务建议，不是对库作者意图的断言。

| 原则 | 对照这个案例看 |
|---|---|
| SRP | 播放会话不等于一轮 View。 |
| OCP | 用监听与媒体源扩展行为。 |
| LSP | 替代实现不能把请求播放当已经播放。 |
| ISP | 小窗只拿展示与必要控制接口。 |
| DIP | 页面依赖 Player 契约。 |
| LoD | 不要直接投递内部 MSG 编号。 |

## 易混点与验证

- **播放状态与可听**：媒体时钟推进和设备音量是两层事实。
- **解绑与释放**：移除 UI 不等于销毁后台会话。
- **验证**：记录 player 身份、线程、状态三元组、Surface 和 release 耗时。模拟切源、切后台、音频焦点变化与旋转。

[闭卷练习 61](../exercises/61-media.md) · ← [60 CameraX：生命周期和硬件资源租约](60-camera.md) · [内容目录](../CONTENTS.md) · [62 Glance 与 Wear：低功耗界面的更新预算](62-glance-wear.md) →
