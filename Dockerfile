# 阶段1：构建阶段
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装构建依赖
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装Python依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY . .

# 创建必要的目录
RUN mkdir -p data logs exports

# 设置环境变量
ENV PYTHONUNBUFFERED=1

# 默认命令
CMD ["python", "-m", "consumable_tracker", "--help"]