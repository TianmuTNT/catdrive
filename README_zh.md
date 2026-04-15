# Catdrive

[English](README.md)

基于 [catbox.moe](https://catbox.moe) 的云存储 CLI 工具，支持 **zstd 压缩** 与 **X25519 + ML-KEM-768 混合后量子加密**。

## 功能

- **上传** 单文件、目录或多个文件（逗号分隔）
- **Zstd 压缩** — 高速高效，目录/多文件自动 tar 打包
- **混合加密** — X25519 ECDH + ML-KEM-768 KEM 经 HKDF 派生密钥，使用 AES-256-GCM 加密
- **自动分块** — 压缩后文件先拆分为 ≤200MB 的块，每块独立加密后上传
- **重试机制** — 每个分块最多重试 3 次上传/下载
- **元数据持久化** — 将密钥、URL、校验和、目录结构等信息保存至 `metadatas.json`
- **逐块完整性校验** — 每个加密块有独立 SHA-256，下载后立即校验，篡改可提前发现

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
上传: 输入 → tar（如需）→ zstd 压缩 → SHA-256 → 分块 ≤200MB → 逐块加密（独立 Nonce + AAD 认证）→ 逐块 SHA-256 → catbox.moe
下载: catbox.moe → 逐块校验 SHA-256（即时失败）→ 逐块解密（AAD 验证）→ 合并明文 → 校验整体 SHA-256 → zstd 解压 → 解包 tar（如需）
```

## 安全性

- **混合后量子加密** — X25519 ECDH + ML-KEM-768 KEM，经 HKDF-SHA256 派生 AES-256-GCM 密钥
- **逐块加密** — 每个 200MB 块使用独立 Nonce 加密，防止 GCM 计数器溢出（>64GB 安全）
- **头部认证 (AAD)** — 加密头部（临时公钥 + MLKEM 密文）和块索引作为 AES-GCM 附加认证数据，篡改头部立即检测
- **逐块完整性** — 每个加密块有独立 SHA-256 存于元数据中，下载后立即校验，无需浪费带宽下载后续块
- **整体完整性** — 原始压缩文件的 SHA-256 在完全解密后验证

## 许可证

本项目使用 [GNU 通用公共许可证 v3.0](LICENSE) 授权。

