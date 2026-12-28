# 练习 23 · Navigation：同一目的地为何有两个 ViewModel

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

Home → A(1) → A(2)，均普通入栈，各 entry 取同一个 VM 类默认 key，会共享吗？

## 2. 改变条件

把 A 的 owner 换成共同父图的 entry 后，弹第二个 A 就应清掉共享 VM 吗？

## 3. 排障与设计

底部标签往返丢失滚动位置，应从哪几层查？

## 4. 包装与身份

在普通目的地 singleTop 成功的路径，entry 对象换了、id 没变。用相同 key 和类型查询 VM 就一定重新构造吗？

[回讲义](../lessons/23-navigation.md) · 做完再看 [独立答案](../answers/23-navigation.md)
