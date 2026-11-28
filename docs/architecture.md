# 前后端架构说明

## 总体结构

```text
┌─────────────────────────────┐
│ 浏览器（frontend/web）       │
│  HTML / CSS / 原生 JS        │
└──────────────┬──────────────┘
               │  HTTP / JSON
               ▼
┌─────────────────────────────┐
│ HTTP 后端（backend）         │
│  RpcRouter / 令牌 / 角色校验 │
│  Service 层 / 状态机 / 事务  │
│  Repository / SQLite        │
│  静态网页托管                │
└──────────────┬──────────────┘
               ▼
        data/app.db（仅后端访问）
```

程序只提供网页端界面。`frontend/api_client.py` 保留为 Python 版 HTTP
客户端，供测试和脚本使用，不参与界面渲染。

## 网页端

`frontend/web/` 是零依赖单页应用：

- `index.html`：页面骨架。
- `styles.css`：暖白 + 珊瑚色主题、响应式布局。
- `app.js`：登录、角色导航、四类角色页面、RPC 调用、弹窗和提示。

浏览器访问 `http://127.0.0.1:8765/` 时，后端从 `frontend/web/` 读取静态文件；
页面中的 `fetch('/api/rpc')` 与 `frontend/api_client.py` 调用的是同一个后端接口。
网页端令牌保存在 `sessionStorage`，刷新页面后自动恢复登录状态。

顾客点餐采用两级页面：`#menu` 先展示商家列表，点击店铺后路由变为
`#menu/<store_id>`，再加载该店的分类与菜品；刷新或分享链接可直接打开
指定店铺。

## 一次业务请求的路径

以顾客下单为例：

1. 顾客在网页端 `#cart` 页面点击“提交订单”。
2. `app.js` 调用 `rpc('order', 'place_order', [...])`，通过 `fetch('/api/rpc')` 发出请求。
3. 请求体形如：

   ```json
   {
     "service": "order",
     "method": "place_order",
     "args": [{"__user__": true}, "CART_xxx", "ADDR_xxx", "少辣", "微信支付", true],
     "kwargs": {}
   }
   ```

4. `backend/server.py` 接收请求，`backend/api.py` 校验令牌和角色。
5. 后端把 `{"__user__": true}` 替换为令牌对应的真实 `User`。
6. `OrderService` 执行订单写入、支付记录、轨迹记录和通知。
7. 结果被 `shared/wire.py` 编码为带类型标记的 JSON。
8. 浏览器拿到 JSON 后直接渲染页面。

同样的请求也可以由 `frontend/api_client.py` 发出，它会借助 `shared/wire.py`
把结果还原成 `Order` 等强类型对象，供测试和脚本断言使用。

## 职责边界

| 层 | 负责 | 不负责 |
|---|---|---|
| `frontend/web` | 布局、交互、展示、错误提示 | 数据库、事务、业务规则 |
| `frontend/api_client` | Python HTTP 调用、令牌、JSON 还原（测试/脚本用） | 业务判断 |
| `backend/api` | 认证、角色白名单、请求校验 | 界面渲染 |
| `backend/services` | 订单状态机、退款、配送、统计、注册审批 | 界面布局 |
| `backend/data` | SQLite、仓储、事务、种子数据 | HTTP |
| `shared/domain` | 领域对象、枚举、异常、金额 | 进程/网络 |

## 身份与权限

- 登录成功后后端生成随机令牌，保存在内存中，返回给客户端。
- 客户端后续请求携带 `Authorization: Bearer <token>`。
- 后端根据令牌找到当前用户，并拒绝未登录请求。
- 服务名和方法名受白名单限制；私有方法（以 `_` 开头）不可远程调用。
- 角色策略在 `backend/api.py` 中集中定义，例如：
  - `admin` 服务只允许平台管理员；
  - `delivery` 服务只允许骑手；
  - `cart`、`account` 服务只允许顾客；
  - 商家写操作只允许商家；
  - `registration` 服务只允许平台管理员：管理员可审批公开的商家/骑手入驻申请；
    创建管理员账号需提交申请，并由另一位管理员审批。
- `/api/register` 与 `/api/apply` 是公开接口，不需要令牌：
  顾客注册立即生效；商家/骑手申请进入待审批状态。
- 即使客户端伪造 `customer_id`/`merchant_id`，后端也会用当前登录用户的 ID 覆盖。

## 为什么保留 shared 层

`shared/domain` 不是“前端访问后端数据库”的通道，而是双方共享的**数据契约**。
它让 Python 侧的测试与脚本能把 JSON 还原成强类型对象，避免退化成字典访问；
浏览器端直接消费 JSON 字段，真正的数据读写仍然只发生在后端。

## 扩展方式

新增业务功能时，通常只需要：

1. 在 `backend/services` 增加服务方法；
2. 在 `backend/api.py` 的角色策略中登记权限；
3. 网页端通过 `rpc('<service>', '<method>', [参数...])` 调用；
4. 如返回新领域对象，在 `shared/domain/models.py` 增加 dataclass；
5. 补充服务测试和 API 测试。
