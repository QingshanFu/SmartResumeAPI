# 数据库表结构与初始化数据说明

## 概述

本项目使用 PostgreSQL 作为主数据库，通过 SQLModel 进行 ORM 管理。

## 数据库表结构

### 1. accounts 表

| 字段名 | 类型 | 长度 | 约束 | 说明 |
|--------|------|------|
| id | String | 32 | PRIMARY KEY, NOT NULL | 账户唯一标识，使用 UUID 生成 |
| name | String | 255 | NOT NULL | 账户名称 |
| email | String | 255 | UNIQUE, NOT NULL | 邮箱地址，唯一约束 |
| plan | String | 50 | NOT NULL | 计划类型 |
| status | String | 20 | NOT NULL | 账户状态 (active, suspended, deleted) |
| quota_daily | Integer | - | NULL | 每日配额，默认 100 |
| quota_monthly | Integer | - | NULL | 每月配额，默认 30000 |
| created_at | DateTime | - | NULL | 创建时间，默认当前时间 |
| updated_at | DateTime | - | NULL | 更新时间，默认当前时间 |

**索引:**
- ix_accounts_email: email 字段唯一索引
- ix_accounts_plan: plan 字段索引
- ix_accounts_status: status 字段索引

### 2. api_keys 表

| 字段名 | 类型 | 长度 | 约束 | 说明 |
|--------|------|------|
| id | String | 32 | PRIMARY KEY, NOT NULL | API 密钥唯一标识，使用 UUID 生成 |
| account_id | String | 32 | FOREIGN KEY, NOT NULL | 关联账户 ID，外键引用 accounts.id，级联删除 |
| key_hash | String | 255 | UNIQUE, NOT NULL | 密钥哈希值，唯一约束 |
| key_prefix | String | 20 | NOT NULL | 密钥前缀 (如 sk_live_xxx) |
| name | String | 255 | NULL | 密钥名称（可选） |
| status | String | 20 | NOT NULL | 密钥状态 (active, revoked) |
| last_used_at | DateTime | - | NULL | 最后使用时间 |
| expires_at | DateTime | - | NULL | 过期时间 |
| created_at | DateTime | - | NULL | 创建时间，默认当前时间 |

**索引:**
- ix_api_keys_account_id: account_id 字段索引
- ix_api_keys_status: status 字段索引
- ix_api_keys_key_prefix: key_prefix 字段索引

### 3. tasks 表

| 字段名 | 类型 | 长度 | 约束 | 说明 |
|--------|------|------|
| id | String | 32 | PRIMARY KEY, NOT NULL | 任务唯一标识，使用 UUID 生成 |
| account_id | String | 32 | FOREIGN KEY, NOT NULL | 关联账户 ID，外键引用 accounts.id，级联删除 |
| task_id | String | 128 | UNIQUE, NOT NULL | 任务 ID，唯一约束 |
| status | String | 20 | NOT NULL | 任务状态 (pending, processing, completed, failed) |
| progress | Integer | - | NULL | 进度百分比，默认 0 |
| resume_id | String | 128 | NULL | 简历 ID |
| result_url | String | 512 | NULL | 结果文件 URL |
| error_message | String | 2048 | NULL | 错误信息 |
| completed_at | DateTime | - | NULL | 完成时间 |
| created_at | DateTime | - | NULL | 创建时间，默认当前时间 |

**索引:**
- ix_tasks_account_id: account_id 字段索引
- ix_tasks_status: status 字段索引
- ix_tasks_task_id: task_id 字段索引

## 数据库关系

- accounts 与 api_keys: 一对多关系 (一个账户可以有多个 API 密钥)
- accounts 与 tasks: 一对多关系 (一个账户可以有多个任务)
- api_keys 和 tasks 通过 account_id 与 accounts 关联，并设置为级联删除

## 初始化数据

### 初始账户数据

在数据库初始化时，会创建一个默认的服务账户：

```python
initial_account = Account(
    id='f7b4736ad1744bb7af85605fd0e039ed',
    name='API Platform Service',
    email='',
    plan='free',
    status='active',
    quota_daily=10,
    quota_monthly=30000,
    created_at=current_time,
    updated_at=current_time
)
```

### 初始 API 密钥数据

在数据库初始化时，会创建一个默认的 API 密钥：

```python
initial_api_key = ApiKey(
    id='0123456789abcdef0123456789abcdef',
    account_id='f7b4736ad1744bb7af85605fd0e039ed',
    key_hash='f784a2804ae08ab1bc6c122131f24cbd4775ced18b6b581e01e04d0467e84216',
    key_prefix='sk_',
    name='default',
    status='active',
    last_used_at=None,
    expires_at=None,
    created_at=current_time
)
```

## 数据库配置

数据库连接通过环境变量配置，使用 PostgreSQL 数据库，连接字符串格式为：

```
postgresql+psycopg://<username>:<password>@<server>:<port>/<database>
```