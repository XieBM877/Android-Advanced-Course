# 解析 30 · Compose：LaunchedEffect 为什么又发请求

[题面](../exercises/30-compose-effects.md) · [源码与讲义](../lessons/30-compose-effects.md)

## 1. 手推

三次。第一次 A、切换到 B 和重新进入 B；第二个 A 仍复用。若前任务已结束，取消它不会产生额外业务工作。

## 2. 改变条件

以真正决定计时身份的 key 启动，用 rememberUpdatedState 保存最新回调并在超时那刻读取。提前把回调值复制到局部常量仍可能捕获旧值。

## 3. 排障与设计

确认 effect 是否离开、它是否另启了 viewModelScope、协程取消是否接到 Call.cancel。即使本地取消生效也可能已到达服务端；检查请求 ID 与提交点，勿用取消承诺远端回滚。

## 4. 被放弃的组合

计算可能已执行但组合未被采用，后者未必进入 onRemembered，也无对应的 onForgotten 清理。把获取与释放放在同一份 DisposableEffect 生命周期内。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
