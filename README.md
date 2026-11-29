# 外卖点餐与配送系统

基于实验二 UML 实现的外卖业务系统。程序采用**前后端分离**结构：

- **前端**：浏览器网页端（HTML / CSS / 原生 JavaScript），只负责界面渲染和交互。
- **后端**：标准库 HTTP 服务，负责业务规则、权限、事务和 SQLite 数据访问。
- **共享层**：领域对象、枚举、异常和 JSON 编解码协议。

前后端是两个独立进程，通过 HTTP + JSON 通信；前端不直接访问数据库。
后端同时托管网页静态资源，浏览器打开 `http://127.0.0.1:8765/` 即可使用。

## 目录结构

```text
外卖点餐与配送系统/
├── frontend/                前端
│   ├── api_client.py           Python HTTP 客户端（测试与脚本用）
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
├── scripts/                 冒烟、用户仿真与代码统计脚本
├── main.py                  一键启动器（自动拉起后端 + 打开浏览器）
└── .pylintrc                Pylint 配置
```

## 启动方式

### 方式一：一键启动（推荐）

```powershell
python main.py
```

启动器会先检查 `http://127.0.0.1:8765`，如果后端未运行，则自动启动
`python -m backend` 子进程，然后在默认浏览器中打开网页端。
按 `Ctrl+C` 会同时结束后端进程。

只启动后端、不打开浏览器：

```powershell
python main.py --no-browser
```

### 方式二：分别启动前后端

终端 1：

```powershell
python -m backend
```

终端 2：直接用浏览器访问 `http://127.0.0.1:8765/`。

自定义端口：

```powershell
python main.py --port 9000
```

或分别启动（后端 9000，前端由浏览器访问）：

```powershell
python -m backend --port 9000
python main.py --server http://127.0.0.1:9000 --no-start-server
```

### 方式三：只打开浏览器

后端已经在运行时，可以直接访问：

```text
http://127.0.0.1:8765/
```

网页端支持四类角色、菜品浏览、购物车下单、订单跟踪、商家接单出餐、
骑手抢单配送、管理员监管与统计。配送人员同一时间只能持有一个进行中的
配送任务（待接单、待取餐或配送中），完成、失败或取消后才能接新单；
「我的配送任务」按接单 / 取餐时间倒序排列，最新任务在前。

商家可在「菜品管理」中新增、编辑、删除菜品：删除会同时清理顾客购物车中的
该菜品，历史订单保留菜品快照；菜品名称限制为三十个字以内，前端与后端
都会校验。菜品不维护库存，可售状态由「上架/下架」和「售罄/恢复可售」控制。

顾客点餐采用「先选商家、再选菜品」两级页面：先在商家列表挑选店铺，
进入店铺后才会看到该店的分类与菜品。地址栏形如 `#menu` / `#menu/s1`，
可直接分享或刷新进入指定店铺。商家列表优先展示营业中的店铺，暂停营业
或已关店的排在最后；店铺内售罄菜品也统一排在最后，避免不可售内容占据首屏。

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
| 商家 | `merchant1` / `merchant2` / `merchant3` / `merchant4` |
| 骑手 | `courier1` / `courier2` |
| 管理员 | `admin` / `admin2` |

登录页会列出以上全部账号，点击账号即可自动填入账号、角色与密码。
商家账号若拥有多家店铺（例如 `merchant1` 同时经营建国路店和大望路店），
登录后可在顶部「当前店铺」下拉框中切换，店铺信息、菜品管理和订单处理
会一起切换到所选店铺。

## 注册与账号审批

- **顾客**：登录页点「立即注册」，填写账号、姓名、手机号、密码后立即创建并自动登录。
- **商家 / 骑手**：登录页点「提交入驻申请」，资料进入待审批状态；平台管理员在
  「账号管理」中**审批**通过后创建账号。商家账号会自动获得一家默认店铺和默认分类。
  管理员不直接创建商家或骑手账号。
- **管理员账号**：登录页不提供管理员申请入口；现任管理员可在「账号管理」中
  直接创建管理员账号，立即生效，无需另一位管理员审批。
- **格式要求**：账号为 4-20 位小写字母、数字或下划线；密码 6-32 位；手机号 11 位。
- 演示数据提供 `admin` 与 `admin2` 两名管理员，可直接登录使用。

## 前后端边界

### 前端

- `frontend/web/`：单页应用，包含登录、四类角色页面、弹窗和提示。
- `frontend/api_client.py`：Python 版 HTTP 客户端，供测试和脚本调用后端。
- 前端不导入 `backend`，不持有数据库连接，不执行事务。

### 后端

- `backend/api.py`：登录、注册、令牌认证、白名单 RPC、角色校验。
- `backend/services/`：订单状态机、支付退款、配送、监管、统计、注册审批。
- `backend/data/`：SQLite 仓储、事务、演示数据。
- 后端不导入 `frontend`，只输出 JSON 并托管静态文件。

### 共享层

`shared/domain/` 是前后端共同遵守的数据契约。Python 侧用同一套 dataclass
接收响应，因此测试与脚本仍然可以使用 `order.status`、`dish.price.format()`
这类强类型属性；浏览器侧直接消费 JSON 字段。

## HTTP 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| POST | `/api/login` | 账号密码登录，返回令牌和用户 |
| POST | `/api/register` | 顾客自助注册，成功即返回令牌 |
| POST | `/api/apply` | 商家 / 骑手提交入驻申请，等待管理员审批 |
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

联调冒烟：

```powershell
python scripts/api_smoke.py
python scripts/smoke_flow.py
```

用户行为仿真（独立开发工具，不参与程序运行）：

```powershell
python scripts/simulate_users.py
```

脚本在临时数据库和随机端口上启动独立后端，用 HTTP 客户端模拟顾客、商家、骑手、
平台管理员四类用户，覆盖 13 个场景、107 项断言：正常下单配送、拒单/取消退款、
配送失败重派、菜品增删改、营业状态、监管、注册审批、越权访问与并发抢单。

代码规模统计：

```powershell
python scripts/code_stats.py
```

代码风格：

```powershell
python -m pylint backend frontend shared tests scripts main.py
```

当前检查结果：159 个测试通过，Pylint 10.00/10。

## 设计说明

- **单机演示定位**：后端默认只监听 `127.0.0.1`，令牌保存在内存中，HTTP 为明文；
  这是课程实验的可运行实现，不应当直接用于生产环境。
- **标准库优先**：运行时只依赖 Python 标准库；浏览器端零依赖，SQLite 存储数据。
- **事务在服务层**：下单、退款、配送状态回写仍由后端服务在同一个 SQLite 事务内完成。
- **共享模型不等于共享数据库**：前端只接收 JSON 还原出的只读对象，无法直接读写数据库。
