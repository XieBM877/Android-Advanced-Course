# 练习 47 · Retrofit 的 Converter、CallAdapter 与 OkHttpCall

先不查讲义。写下结论、关键分支和前提；无法确定时说明缺哪条证据。

## 1. 手推

Call<List<User>> 由哪个工厂处理 List，哪个决定外层返回形式？

## 2. 改变条件

同一个接口把可选 Query 换成必经 Path，仍传 null 呢？

## 3. 排障与设计

404 业务错误没有转成 ErrorDto，怎样实现并验证？

[回讲义](../lessons/47-retrofit-call.md) · 做完再看 [独立答案](../answers/47-retrofit-call.md)
