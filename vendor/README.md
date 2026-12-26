构建容器时可使用和目标架构匹配的 Python 3.11 基础依赖缓存，缓存不入库。没有缓存时 Dockerfile 从 requirements.txt 安装。如果 PyPI 下载超时，在 ARM64 主机运行以下命令预取基础依赖。

```sh
uv pip install -r requirements.txt --target vendor/linux-aarch64 --python-platform aarch64-manylinux_2_28 --python-version 3.11
```

变更依赖版本时请重建缓存。完整检索容器还需要安装 requirements-search.txt。

在同一架构上预取完整检索版的依赖可运行下面的命令，基础和完整缓存分开使用。

```sh
uv pip install -r requirements.txt -r requirements-search.txt --target vendor/linux-aarch64-search --python-platform aarch64-manylinux_2_28 --python-version 3.11
```
