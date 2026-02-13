# Catdrive

[English](README.md)

基于 [catbox.moe](https://catbox.moe) 的云存储 CLI 工具，支持 **zstd 压缩** 与 **X25519 + ML-KEM-768 混合后量子加密**。

## 功能

- **上传** 单文件、目录或多个文件（逗号分隔）
- **Zstd 压缩** — 高速高效，目录/多文件自动 tar 打包
- **混合加密** — X25519 ECDH + ML-KEM-768 KEM 经 HKDF 派生密钥，使用 AES-256-GCM 加密
- **自动分块** — 加密后文件自动拆分为 ≤200MB 的块以满足 catbox 上传限制
- **重试机制** — 每个分块最多重试 3 次上传/下载
- **元数据持久化** — 将密钥、URL、校验和、目录结构等信息保存至 `metadatas.json`
- **完整性校验** — 下载后通过 SHA-256 校验和验证数据完整性

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### 上传

```bash
# 单文件
python catdrive.py upload myfile.txt

# 目录
python catdrive.py upload ./my_folder

# 多文件（逗号分隔）
python catdrive.py upload file1.txt,file2.txt,file3.txt

# 自定义名称
python catdrive.py upload myfile.txt --name backup
```

### 下载

```bash
# 通过 UUID 还原
python catdrive.py download <uuid>

# 还原到指定目录
python catdrive.py download <uuid> -o ./restored
```

### 列表与详情

```bash
# 列出所有条目
python catdrive.py list

# 查看详细信息（包括目录结构）
python catdrive.py info <uuid>
```

### 输出示例

```
> python catdrive.py info <uuid>
Name:     my_project
Type:     folder
Chunks:   3
Checksum: a1b2c3d4...
Structure:
  my_project/
  ├── src/
  │   ├── main.py (12.5KB)
  │   └── utils.py (3.2KB)
  ├── README.md (1.8KB)
  └── config.json (256B)
```

## 数据流

```
上传: 输入 → tar（如需）→ zstd 压缩 → SHA-256 → X25519+MLKEM768 加密 → 分块 ≤200MB → catbox.moe
下载: catbox.moe → 合并分块 → 解密 → 校验 SHA-256 → zstd 解压 → 解包 tar（如需）
```

## 许可证

本项目使用 [GNU 通用公共许可证 v3.0](LICENSE) 授权。
