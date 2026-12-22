# VMware Workstation 汉化补丁工程

本工程用于**按 Workstation 版本维护、复现和适配简体中文汉化补丁**。当前基线版本为
VMware Workstation Pro 26H2（26.5.0 build-25993741），由 26H1u1 旧补丁适配而来。

> 工程只保存汉化所需的脚本、配置、补丁数据和资源，不包含 VMware 安装包本体。
> 内嵌资源来自用户提供的旧汉化补丁与已安装的官方多语言资源，仅供本机汉化研究与个人使用；
> VMware / Broadcom 商标与二进制文件归其权利人所有，本工程与 Broadcom 无关。

## 当前可交付成品

工程 `versions\26H2-25993741` 编译得到的 26H2 补丁已放在上级目录：

- `..\Patch_Vmware_26H2-25993741.exe`（SHA-256
  `3e28ad6e1bb3d3573bced6b26710a35f824a81b9b2a4b93831b68ea7b87c5bf0`）
- 说明与验证记录：`..\README_26H2.md`
- 实际界面预览：`..\preview_26H2_wordmark.png`、`..\preview_26H2_zh_CN.png`

Inno 重新编译会写入新的构建时间戳，因此**相同源码重新编译出的安装包哈希可能不同**，
但其中的资源和补丁数据相同。`version.json` 的 installer 哈希记录的是随附成品。

## 目录结构

```text
VMware-Patch-Chinese/
├─ README.md                 本文件：工程用途与快速开始
├─ DEVELOPMENT.md            下个版本适配的完整检查清单
├─ CHANGELOG.md              补丁工程变更记录
├─ THIRD_PARTY_NOTICES.md    第三方组件说明
├─ requirements.txt          Python 依赖（pefile）
├─ .gitignore
├─ tools/
│  ├─ bin/
│  │  └─ xdelta3_x86_64_win.exe    沿用旧补丁的 xdelta3 3.1.0
│  ├─ vmwarebase_patch.py          自动定位语言分支 + Darwin GOS 表，生成修补 DLL
│  ├─ rebuild_payload.ps1          从官方 vmwarebase.dll 一键重建 VCDIFF
│  ├─ sync_artwork.py              从官方新版语言 DLL 同步版本字标 PNG 到 zh_CN DLL
│  ├─ catalog_tool.py              审计 vmware.vmsg 缺译键、合并翻译并校验占位符
│  ├─ build.ps1                    调用 Inno Setup 编译安装包
│  └─ verify.py                    按 version.json 校验工程资产/安装结果
├─ translations/
│  └─ 26H2-25993741.added-messages.json   26H2 新增/改名的 35 条翻译
└─ versions/
   └─ 26H2-25993741/
      ├─ version.json             版本号、偏移摘要、官方/补丁后/资源/安装包哈希
      ├─ vmwarebase-patch-report.json  分析器输出的逐字节补丁报告
      ├─ patch.iss                Inno Setup 7.1.0 脚本（此版本专用）
      ├─ payload/
      │  └─ vmwarebase.dll.vcdiff       344 字节 VCDIFF（LZMA 二次压缩）
      └─ resources/messages/zh_CN/
         ├─ vmappsdk-zh_CN.dll          已替换 26H2 官方字标的资源 DLL
         ├─ vmui-zh_CN.dll              旧汉化兼容资源 DLL
         └─ vmware.vmsg                 7131 条消息目录（覆盖 26H2 全部 7055 键）
```

`.tools/`、`dist/`、`test-output/` 是本地缓存/构建产物，已在 `.gitignore` 中排除。
若本机已有 `.tools/inno/ISCC.exe` 可直接编译；否则 `build.ps1 -BootstrapInno` 会从
Inno Setup 官方 GitHub Release 下载并安装到 `.tools/inno`（当前工作区已缓存）。

## 补丁究竟改了什么

1. **语言选择重定向（`vmwarebase.dll` `.text`）**
   - 26H2：RVA `0x144314` 处 `cmp eax, 0x11`（日语）改为 `cmp eax, 0x04`（中文）。
   - RVA `0x14431A` 的 `lea` 重定位量由指向 `"ja"` 改为指向 `"zh_CN"`（RVA `0x4D54E4`）。
   - 效果：主语言为中文的系统加载 `messages\zh_CN` 下的中文资源。
2. **Darwin GOS 解锁（旧汉化补丁原有行为）**
   - 26H2：`.rdata` RVA `0x525690`、`0x6393F0` 起各 21 条记录（20 个 `darwin*` + 1 个哨兵），
     步长 `0x48`，每条的标志字节 `0x3E → 0x3F`（置最低位）。
   - 说明：这是旧 26H1u1 汉化补丁**原本就附带**的 macOS 客户机表解锁，不是本次新增；
     为保持“基于旧补丁适配”的行为一致而保留。如果下一版只想做纯语言汉化，可在
     `tools/vmwarebase_patch.py` 中停用 Darwin 部分并同步更新 `version.json`。
3. **中文消息目录**
   - `vmware.vmsg` 在旧汉化 7096 条基础上补齐 26H2 新增/改名的 35 条，共 7131 条；
     相对 26H2 官方 ja/es/fr 并集（7055 键）缺失为 0，保留 76 条旧版遗留键。
4. **版本字标等内嵌美术资源**
   - 主页 `WORKSTATION PRO™ 26H1` 是 `vmappsdk-zh_CN.dll` 内的多分辨率 PNG，不是文本。
   - 已把该 DLL 的 10 个 PNG 替换为官方 26H2 语言包同名资源：
     浅色字标 `14160–14163`、深色字标 `16160–16163`、VMware by Broadcom 标志 `14193/16193`。
   - 仅这些 PNG 字节改变（语言仍为 2052，资源数仍为 2917、PNG 仍为 359）。

## 快速开始

环境：Windows x64、PowerShell 7；Python 3.10+ 并安装 `requirements.txt`。
当前会话自带 Python 位于 `C:\Users\xiaom\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`。

```powershell
# 进入工程
cd F:\Patch\VMware-Patch-Chinese
pip install -r requirements.txt

# 1) 校验工程资产与本机已安装结果（只读）
python tools\verify.py versions\26H2-25993741 `
  --install-dir "C:\Program Files\VMware\VMware Workstation" `
  --official-dll "C:\Program Files\VMware\VMware Workstation\vmwarebase.dll.bak" `
  --installer ..\Patch_Vmware_26H2-25993741.exe

# 2) 只分析官方 vmwarebase.dll 的补丁点（不改文件）
python tools\vmwarebase_patch.py analyze "C:\Program Files\VMware\VMware Workstation\vmwarebase.dll.bak"

# 3) 从官方原版 DLL 重建当前版本的 VCDIFF 并做回放校验
pwsh -File tools\rebuild_payload.ps1 -VersionDir versions\26H2-25993741 `
  -OfficialDll "C:\Program Files\VMware\VMware Workstation\vmwarebase.dll.bak" `
  -Python "C:\Users\xiaom\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"

# 4) 检查中文消息目录覆盖情况
python tools\catalog_tool.py report `
  --zh versions\26H2-25993741\resources\messages\zh_CN\vmware.vmsg `
  --official-dir "C:\Program Files\VMware\VMware Workstation\messages"

# 5) 重新编译安装包（输出到 dist\；-TestBuild 输出到 test-output\）
pwsh -File tools\build.ps1 -VersionDir versions\26H2-25993741
```

**下个版本如何适配**请按 [DEVELOPMENT.md](DEVELOPMENT.md) 的步骤执行。
