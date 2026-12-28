# 练习 61 · Media3：播放意图、实际播放与释放

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

READY、playWhenReady=true，但存在抑制原因，isPlaying 是什么？

## 2. 改变条件

把播放器提升到服务作用域后，Activity.onDestroy 是否还应该直接 release？

## 3. 排障与设计

退出页面时偶发卡顿，应怎样验证 release 的影响？

## 4. 只看一个回调

处于 BUFFERING 时由暂停改为希望播放，为什么 isPlaying 可能没有变化？

[回讲义](../lessons/61-media.md) · 做完再看 [独立答案](../answers/61-media.md)
