# 解析 47 · Retrofit 的 Converter、CallAdapter 与 OkHttpCall

[题面](../exercises/47-retrofit-call.md) · [源码与讲义](../lessons/47-retrofit-call.md)

## 1. 手推

适配器处理 Call 外形并给出 responseType；响应转换器依据 List<User> 读取成功正文。运行时只看 List.class 会丢掉元素类型。

## 2. 改变条件

Query 可省略，Path 为空会在构建时失败。抓不到请求不代表网络故障，先看参数绑定异常。

## 3. 排障与设计

在边界单独取 errorBody 并选择 ErrorDto 的转换器，限制大小、关闭资源并提供解析失败降级。用 404 JSON、404 HTML 和 204 验证不把错误当成功用户。

## 4. 创建与解析

在自有测试客户端记录实际进入 OkHttp 应用拦截器的次数。前者可在构造 Request 时失败而从未进入，后者已进入且有原始响应；再用转换器日志核对第二种。

**自评**：每题 2 分，现象和推导各 1 分。开放题可有其他实现，必须说明如何验证。
