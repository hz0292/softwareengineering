# 外卖点餐与配送系统

基于实验二 UML 实现的外卖业务系统。程序采用**前后端分离**结构：

- **前端**：同时提供 Tkinter 桌面客户端和浏览器网页端，只负责界面渲染和交互。
- **后端**：标准库 HTTP 服务，负责业务规则、权限、事务和 SQLite 数据访问。
- **共享层**：领域对象、枚举、异常和 JSON 编解码协议。

前后端是两个独立进程，通过 HTTP + JSON 通信；前端不直接访问数据库。
后端同时托管网页静态资源，因此网页端和桌面端可以共用同一套 API。

## 目录结构

```text
外卖点餐与配送系统/
├── frontend/                前端
│   ├── api_client.py           HTTP 客户端与远程服务代理
│   ├── __main__.py             python -m frontend 桌面端入口
│   ├── ui/                     Tkinter 页面、对话框、主题与组件
│   └── web/                    网页端 HTML / CSS / JavaScript
├── backend/                 后端
│   ├── api.py                  JSON-RPC 路由、登录令牌、角色校验
│   ├── server.py               HTTP 服务器
│   ├── __main__.py             python -m backend 入口
│   ├── data/                   SQLite、仓储、演示数据
│   └── services/               业务服务与事务编排
├── shared/                  前后端共享契约
│   ├── domain/                 领域模型、枚举、异常、金额、状态机
│   └── wire.py                 JSON 编解码协议
├── data/                    SQLite 数据库与后端日志
├── tests/                   后端单元测试 + 前后端接口测试
├── scripts/                 冒烟与联调脚本
├── main.py                  一键启动器（自动拉起后端 + 客户端）
└── .pylintrc                Pylint 配置
```

## 启动方式

### 方式一：一键启动（推荐）

```powershell
python main.py
```

启动器会先检查 `http://127.0.0.1:8765`，如果后端未运行，则自动启动
`python -m backend` 子进程，再打开 Tkinter 客户端。关闭客户端时会同时结束后端进程。

### 方式二：分别启动前后端（桌面端）

终端 1：

```powershell
python -m backend
```

终端 2：

```powershell
python -m frontend
```

自定义端口：

```powershell
python -m backend --port 9000
python -m frontend --server http://127.0.0.1:9000
```

### 方式三：网页端

```powershell
python main.py --web
```

会自动启动后端并在默认浏览器中打开 `http://127.0.0.1:8765/`。
也可以先运行 `python -m backend`，然后手动访问该地址。

网页端支持四类角色、菜品浏览、购物车下单、订单跟踪、商家接单出餐、
骑手抢单配送、管理员监管与统计，与桌面端共用同一套后端 API。

顾客点餐采用「先选商家、再选菜品」两级页面：先在商家列表挑选店铺，
进入店铺后才会看到该店的分类与菜品。

重置演示数据：

```powershell
python -m backend --reset
```

或：

```powershell
python main.py --reset
```

## 演示账号

密码统一为 `123456`。

| 角色 | 账号 |
|---|---|
| 顾客 | `customer1` / `customer2` |
| 商家 | `merchant1` / `merchant2` |
| 骑手 | `courier1` / `courier2` |
| 管理员 | `admin` |

## 前后端边界

### 前端

- `frontend/ui/`：页面、对话框、表格、主题。
- `frontend/api_client.py`：把服务调用转为 HTTP 请求，并把 JSON 还原为领域对象。
- 前端不导入 `backend`，不持有数据库连接，不执行事务。

### 后端

- `backend/api.py`：登录、令牌认证、白名单 RPC、角色校验。
- `backend/services/`：订单状态机、库存、支付退款、配送、监管、统计。
- `backend/data/`：SQLite 仓储、事务、演示数据。
- 后端不导入 `frontend`，不知道 Tkinter 的存在。

### 共享层

`shared/domain/` 是前后端共同遵守的数据契约。客户端用同一套 dataclass
接收响应，因此界面代码仍然可以使用 `order.status`、`dish.price.format()`
这类强类型属性。

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/login` | 账号密码登录，返回令牌和用户 |
| POST | `/api/logout` | 注销当前令牌 |
| POST | `/api/rpc` | 白名单业务方法调用 |

`/api/rpc` 请求示例：

```json
{
  "service": "catalog",
  "method": "search_dishes",
  "args": ["牛肉"],
  "kwargs": {"sort": "price_asc"}
}
```

响应：

```json
{"result": [...]}
```

请求头需要携带：

```text
Authorization: Bearer <token>
```

后端只允许白名单内的服务和公开方法，并会按角色校验（顾客、商家、骑手、管理员）。
客户端参数中的当前用户对象只发送占位符，真实用户由后端根据令牌注入，避免伪造身份。

## 测试与检查

```powershell
python -m unittest discover -s tests -v
```

覆盖内容：

- 金额、状态机、认证、目录、购物车、订单、配送、统计、监管、事务
- HTTP 登录、令牌失效、角色越权、JSON 类型还原、完整下单配送流程

联调与界面冒烟：

```powershell
python scripts/api_smoke.py
python scripts/ui_smoke.py
```

代码风格：

```powershell
python -m pylint backend frontend shared tests scripts main.py
```

当前检查结果：133 个测试通过，Pylint 10.00/10。

## 设计说明

- **单机演示定位**：后端默认只监听 `127.0.0.1`，令牌保存在内存中，HTTP 为明文；
  这是课程实验的可运行实现，不应当直接用于生产环境。
- **标准库优先**：运行时只依赖 Python 标准库；Tkinter 负责桌面界面，SQLite 存储数据。
- **事务在服务层**：下单、退款、配送状态回写仍由后端服务在同一个 SQLite 事务内完成。
- **共享模型不等于共享数据库**：前端只接收 JSON 还原出的只读对象，无法直接读写数据库。
