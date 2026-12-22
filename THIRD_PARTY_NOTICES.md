# 第三方组件与来源说明

- **xdelta3 3.1.0**（`tools/bin/xdelta3_x86_64_win.exe`）：沿用旧汉化补丁附带的 Windows x64 可执行文件，用于生成/回放 VCDIFF。xdelta3 由 Joshua MacDonald 开发，版权与许可证见其上游项目（https://github.com/jmacd/xdelta）；本工程仅随补丁工具调用，未修改该程序。
- **Inno Setup 7.1.0**：仅作为本地编译工具由 `tools/build.ps1 -BootstrapInno` 从 jrsoftware 官方 GitHub Release 下载到 `.tools/`，不随源代码分发；版权归 Jordan Russell / Martijn Laan 等所有。
- **Python 依赖**：`pefile`（MIT 许可）仅用于解析/定位 PE 资源；见 `requirements.txt`。
- **VMware 资源**：`versions/26H2-25993741/resources/messages/zh_CN/` 下的 DLL、消息目录来自用户提供的旧汉化补丁，以及从本机官方 VMware Workstation 26H2 多语言资源中提取的同名版本字标 PNG。VMware、Workstation、Broadcom 及相关徽标是其各自权利人的商标；本工程与 Broadcom 无关联，不分发 VMware 安装包，资源仅供本机个人汉化适配使用。
