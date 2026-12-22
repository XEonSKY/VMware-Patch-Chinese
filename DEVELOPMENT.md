# 下个 Workstation 版本的汉化适配指南

以下流程把“旧版已工作的补丁”迁移到新版本。原则：**先保存官方原版文件，所有操作在副本/版本目录里做，最后才安装验证**。

## 0. 准备官方原版

1. 安装或解包新版本的原版 VMware Workstation（不要安装任何第三方解锁/汉化）。
2. 记录三组版本号：安装包文件名里的 release/build（如 `26H2-25993741`）、`vmware.exe` 的 4 段文件版本（如 `26.5.0.3975`）、注册表 `HKLM\SOFTWARE\VMware, Inc.\VMware Workstation\ProductVersion`（如 `26.5.0.25993741`）。
3. 备份新官方 `vmwarebase.dll`（未打补丁前它就是 `*.bak` 的候选）。`tools\verify.py --official-dll` 会校验它的哈希。
4. 官方安装目录 `messages\ja`、`messages\es`、`messages\fr` 是后续翻译审计和版本美术资源的对照来源。

## 1. 新建版本目录

```powershell
$v = "versions\26H3-<build>"   # 示例名称
New-Item -ItemType Directory -Force "$v\payload","$v\resources\messages\zh_CN"
Copy-Item versions\26H2-25993741\patch.iss $v\patch.iss
# 以当前最新已汉化资源为下一版起点
Copy-Item versions\26H2-25993741\resources\messages\zh_CN\* "$v\resources\messages\zh_CN\"
```

`version.json` 可从 26H2 复制后逐项更新；`patch.iss` 中所有版本常量见第 3 步。

## 2. 重新定位并生成二进制补丁

```powershell
python tools\vmwarebase_patch.py analyze <官方新版>\vmwarebase.dll --json work\new-analysis.json
pwsh -File tools\rebuild_payload.ps1 -VersionDir $v -OfficialDll <官方新版>\vmwarebase.dll
```

`vmwarebase_patch.py` 不依赖固定 RVA：

- 在 `.text` 搜索 `cmp eax,0xa / cmp eax,0xc / cmp eax,0x11 / lea rcx,[rip+disp] → "ja"` 的分支形状；确认唯一后把 `0x11` 改 `0x04`，把 `lea` 重定位到镜像内唯一的 `"zh_CN"` 字符串。
- 在 `.rdata` 扫描步长 `0x48`、首 dword 低字节 `0x3E`、`+8` 指向 `darwin*` 的记录；连续记录及其后的空指针哨兵组成一张表，把每条的 `0x3E` 改为 `0x3F`。当前版本应发现两张表，各 20 个命名记录 + 1 哨兵。
- 若任一步找不到或数量异常，工具返回非零且不写候选。此时用 `analyze --json` 报告对比新旧 DLL；多半是编译器/代码布局变化，需要更新 `vmwarebase_patch.py` 的模式并补充测试，而不是照抄旧偏移。
- 成功后 `rebuild_payload.ps1` 会生成相对文件名的 344 字节级 VCDIFF，自动解码回放比对 SHA-256，并把有效载荷写入 `payload\vmwarebase.dll.vcdiff`、报告写入 `vmwarebase-patch-report.json`。
- 如果未来只需要中文化、不需要旧补丁附带的 Darwin GOS 解锁，可在 `vmwarebase_patch.py` 中让 `find_darwin_tables`/`apply` 跳过目标表，并在 `version.json` 记录 changed_byte_count=3。

## 3. 更新安装脚本常量

`versions\<版本>\patch.iss` 是版本专用脚本，用 `26H2-25993741\patch.iss` 作模板，至少更新：

- `#define PatchVersion`（例如 `26.5.0.3975`）、`#define PatchBuild`（`25993741`）
- `AppVersion`、`VersionInfoVersion`、`VersionInfoProduct*`、`OutputBaseFilename`
- `[Code]` 中 `SupportedVersion`、`SupportedBuild`、`OfficialSHA256`、`PatchedSHA256`
- 若目录布局变化，更新 `[Files]` 里资源与 `tools\bin\xdelta...` 的相对路径

脚本会先校验安装版本，再校验待修改 DLL 的 SHA-256；只对确切官方原版应用补丁；已打补丁时自动走幂等路径只刷新资源。修改 `xdelta3` 或先备份旧 `vmwarebase.dll.bak` 的逻辑保留即可。

## 4. 审计并补齐中文消息目录

```powershell
python tools\catalog_tool.py report --zh $v\resources\messages\zh_CN\vmware.vmsg `
  --official-dir "<新版本>\messages" --json work\missing.json
```

- `missing.json` 的 `missing[]` 列出新版本 ja 源文案（可参考 es/fr 对照语义）。逐条翻译到 `translations\<新版本>.added-messages.json`，键为消息 key，值为中文。
- 建议沿用旧目录术语（“虚拟机”“快照/检查点”“客户机”“主机”“数据存储”等），保留 `%1$s`、`%1$d`、`%1$u`、`%1$I64u` 等格式符以及 `|0A`（换行）、`|22`（引号）、`|7C`（竖线）等 VMware 管道转义；不要把英文直引号写进值内。
- 合并并校验：

```powershell
python tools\catalog_tool.py merge --zh $v\resources\messages\zh_CN\vmware.vmsg `
  --translations translations\<新版本>.added-messages.json `
  --output $v\resources\messages\zh_CN\vmware.vmsg `
  --reference "<新版本>\messages\ja\vmware.vmsg"
python tools\catalog_tool.py report --zh $v\resources\messages\zh_CN\vmware.vmsg `
  --official-dir "<新版本>\messages" --fail-on-missing
```

- `report` 的“legacy extra”是旧版本保留的废弃键，一般无害无需删除。
- 除 `vmware.vmsg` 外，中文界面还来自两个 MUI 资源 DLL；若新版本引入全新对话框/菜单，可对比官方 `vmui-ja.dll` / `vmappsdk-ja.dll` 的资源 ID，评估是否需补资源或更新旧汉化 DLL。

## 5. 刷新内嵌版本字标和其他美术资源

旧 `vmappsdk-zh_CN.dll` 可以继续用，但其中的主页大图是位图，**必须**随新版本更新，否则会像 26H1 字标那样残留旧版本号：

```powershell
python tools\sync_artwork.py `
  --target $v\resources\messages\zh_CN\vmappsdk-zh_CN.dll `
  --official "<新版本>\messages\ja\vmappsdk-ja.dll"
```

- 默认会替换 10 个 PNG：浅色字标 `14160–14163`、深色字标 `16160–16163`、Broadcom 标志 `14193、16193`。工具通过 Win32 `UpdateResourceW` 在副本上原位替换并保留目标语言 `2052`。
- 如果新版本把这些 ID 换成了新资源，先比较新旧 `vmappsdk-ja.dll` 中 PNG 的尺寸/哈希，找到大字标并传 `--ids`。`sync_artwork.py` 可在已更新文件上幂等运行（同一内容重打包 SHA-256 不变）。
- 安装到本机后**务必打开真实界面查看主页字标、浅/深色主题**；必要时用 `jq`/Python 再核对资源数量与哈希。`version.json` 记录更新后的 DLL 哈希与 `updated_png_ids`。
- `vmui-zh_CN.dll` 当前与新版官方资源结构一一对应，可保留；若未来改动，需同样核对。

## 6. 生成清单、编译并验证

1. 更新 `version.json`：版本号、官方/补丁后 `vmwarebase.dll` 哈希（可由 `rebuild_payload.ps1` 输出获得）、资源哈希/大小、VCDIFF 哈希、安装包哈希、字标资源 ID、新增翻译条数等。
2. 编译：

```powershell
pwsh -File tools\build.ps1 -VersionDir $v -BootstrapInno   # 第一次自动取官方 Inno Setup 7.1.0
```

发布构建输出在 `dist\`，`-TestBuild` 输出不提权测试版到 `test-output\`。安装脚本未签名，公开分发需自行签名并遵守各方许可。

3. 自动校验：

```powershell
python tools\verify.py $v --official-dll <官方原版.dll> --installer dist\<产物>.exe
```

4. 安装前先在隔离副本上测：复制整个 Workstation 安装目录，临时把注册表 `HKLM\SOFTWARE\VMware, Inc.\VMware Workstation` 的 `InstallPath`/`InstallPath64` 指到副本（务必 `try/finally` 恢复），用 `-TestBuild` 包 `/VERYSILENT` 安装，核对日志退出码、DLL/资源哈希、备份链、临时文件清理、错误版本拒绝、重复运行幂等。**注意**：任何从副本启动的 `vmware.exe` 仍共享 `%APPDATA%\VMware`，可能改写用户库存；测试前备份该目录，或在独立 Windows 用户/虚拟机中运行。
5. 正式安装后运行 `verify.py --install-dir ...`，并启动真实 `vmware.exe` 目视确认：主界面中文、主页字标为新版本号、菜单/对话框无缺字乱码。

## 26H2 基线验证记录（可作为测试模板）

- 官方 26H2 `vmwarebase.dll`：SHA-256 `a509567c…5ea84a5`，大小 7,946,672。
- 应用 `vmwarebase_patch.py` 后：45 个字节改变（1 个语言立即数 + 2 个 lea 重定位字节 + 42 个 Darwin 标志），SHA-256 `f1f9a8e3…d924ef9`；VCDIFF 344 字节 SHA-256 `40dca982…a7cd6`。
- 副本上测试包安装成功、幂等重跑成功、错误版本 26.0.1 被拒绝且无文件改动。
- 实际安装后：四个 VMware 服务 Running；`vmware.exe` 加载 `messages\zh_CN\vmui-zh_CN.dll` 与 `vmappsdk-zh_CN.dll`；主页显示 `WORKSTATION PRO™ 26H2`，三块按钮“创建新的虚拟机 / 打开虚拟机 / 连接远程服务器”均为中文。
- `verify.py` 对工程资产 + 本机安装 + 成品安装包共 11/11 项通过。
