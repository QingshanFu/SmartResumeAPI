# FastAPI 项目 - 后端

## 环境要求

* [Docker](https://www.docker.com/)。
* [uv](https://docs.astral.sh/uv/) 用于 Python 包和环境管理。

## 依赖服务

本项目需要运行以下服务：

### 数据库
- PostgreSQL 数据库用于存储应用数据
- 通过 `backend.env` 中的环境变量配置连接

### 缓存
- Redis 缓存用于临时数据存储和会话管理
- 通过 `backend.env` 中的环境变量配置连接

### 队列
- RabbitMQ 用于任务队列管理
- 通过 `backend.env` 中的环境变量配置连接

## Docker Compose

按照 [../development.md](../development.md) 中的指南使用 Docker Compose 启动本地开发环境。

### 启动服务
要一次性启动所有服务（FastAPI、Redis、RabbitMQ）：
```console
$ docker compose up
```

## FastAPI 服务器

### FastAPI 启动命令
手动启动 FastAPI 服务器（需要依赖项正在运行）：
```console
$ fastapi run app/main.py
```

开发模式（带热重载）：
```console
$ fastapi run --reload app/main.py
```

### FastAPI 依赖项
启动 FastAPI 服务器之前，请确保以下服务正在运行：
- PostgreSQL 数据库
- Redis 缓存
- RabbitMQ 队列

FastAPI 应用将在启动时自动连接到这些服务。

## 数据库初始化

### 初始化命令
初始化数据库并添加初始数据：
```console
$ python -m app.initial_data
```

此命令将设置数据库结构并添加必要的初始数据。

## Worker 进程

### Worker 启动命令
手动启动任务工作进程：
```console
$ python -m app.workers.task
```

此工作进程处理来自 RabbitMQ 队列的后台任务，例如简历分析任务。

### Worker 依赖项
工作进程需要：
- RabbitMQ 队列服务
- PostgreSQL 数据库
- Redis 缓存（如果工作进程任务使用缓存）
